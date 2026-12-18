"""EP-03.1: score the fresh held-out judgements once, for every arm (run from the repo root).

    python3 -I docs/engineering/ai-engineering/benchmarks/ep031/kit/score_heldout.py \
        QRELS SHA256 COMMIT OUT.json

Refuses to run if the judgements' SHA-256 differs from the one recorded when they were
written. Arms: A, the ADRs a spec names read whole without retrieval; B, the shipped v3
retriever, from the question alone and with the named ADRs; C, v3 fused with the
standard-library LSA index; the v3 ablations; and the EP-02/03 retriever exactly as it
shipped (its own code and grader, from git), as a historical reference.
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[6]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import engineering_rag as rag  # noqa: E402
import lsa_hybrid  # noqa: E402

EP0203_COMMIT = "b0692e4"  # the EP-02/03 retriever as shipped


def group(query: dict) -> str:
    path = next(r["path"] for r in query["relevant"] if r["grade"] == 2)
    if path.startswith("docs/adr/"):
        return "ADR"
    if path == rag.MAP_PATH:
        return "map"
    return "other docs"


def breakdown(qrels: list[dict], rows: list[dict]) -> dict[str, dict[str, float]]:
    by_id = {q["id"]: group(q) for q in qrels}
    out: dict[str, dict[str, float]] = {}
    for name in sorted(set(by_id.values())):
        ranks = [r["governing_rank"] for r in rows if by_id[r["id"]] == name]
        out[name] = {
            "queries": len(ranks),
            "governing@1": round(sum(r == 1 for r in ranks) / len(ranks), 3),
            "recall@5": round(sum(r is not None for r in ranks) / len(ranks), 3),
        }
    return out


def shipped_ep0203(qrels_path: Path, commit: str) -> dict:
    source = subprocess.run(
        ["git", "-C", str(ROOT), "show", f"{EP0203_COMMIT}:scripts/engineering_rag.py"],
        capture_output=True,
        check=True,
    ).stdout
    target = ROOT / "dist" / "ep031" / "engineering_rag_ep0203.py"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(source)
    spec = importlib.util.spec_from_file_location("engineering_rag_ep0203", target)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module  # dataclasses look their module up while it loads
    spec.loader.exec_module(module)
    report = module.evaluate(qrels_path, commit)
    return report["systems"]["passage BM25 + prior + thesaurus (prototype)"]


def main() -> int:
    qrels_path, digest, commit, out = Path(sys.argv[1]), sys.argv[2], sys.argv[3], sys.argv[4]
    actual = hashlib.sha256(qrels_path.read_bytes()).hexdigest()
    if actual != digest:
        print(f"refused: {qrels_path} has SHA-256 {actual}, recorded {digest}", file=sys.stderr)
        return 2
    qrels = json.loads(qrels_path.read_text(encoding="utf-8"))["queries"]
    report = rag.evaluate(qrels_path, commit)
    for name, system in report["systems"].items():
        if "queries" in system and "governing@1" in system:
            system["by_source"] = breakdown(qrels, system["queries"])
    index = rag.build(commit)
    latent = lsa_hybrid.LatentIndex(index)
    for mode in ("lsa", "rrf", "blend"):
        rows = []
        for query in qrels:
            results = lsa_hybrid.fused(index, latent, query["query"], mode)
            grades = [rag.grade(p, query["relevant"], False) == 2 for _, p in results]
            first = next((i for i, g in enumerate(grades) if g), None)
            rows.append({"id": query["id"], "governing_rank": None if first is None else first + 1})
        count = len(rows)
        report["systems"][f"C: v3 + LSA ({mode})"] = {
            "governing@1": round(sum(r["governing_rank"] == 1 for r in rows) / count, 3),
            "recall@5": round(sum(r["governing_rank"] is not None for r in rows) / count, 3),
            "by_source": breakdown(qrels, rows),
            "queries": rows,
        }
    shipped = shipped_ep0203(qrels_path, commit)
    report["systems"]["EP-02/03 as shipped (own code and grader)"] = {
        key: shipped[key] for key in ("governing@1", "recall@5", "mrr", "mean_chars_top5")
    }
    report["sha256"] = actual
    Path(out).write_text(json.dumps(report, indent=1), encoding="utf-8")
    for name, system in report["systems"].items():
        if "governing@1" in system:
            print(f"{name:48} G@1 {system['governing@1']:.3f}  G@5 {system['recall@5']:.3f}")
        else:
            print(f"{name:48} contained {system['governing contained']:.3f}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
