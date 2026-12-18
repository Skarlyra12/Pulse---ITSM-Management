"""EP-03.2: score the fresh held-out judgements once, for every arm (run from the repo root).

    python3 -I docs/engineering/ai-engineering/benchmarks/ep032/kit/score_heldout.py \
        QRELS SHA256 COMMIT OUT.json

Refuses to run if the judgements' SHA-256 differs from the one recorded when they were
written. Arms, frozen before scoring:
  A  the sources the spec names (and ADRs the question names) read whole; when nothing is
     named, the canonical documents of the kinds the question routes to;
  B  lexical retrieval with knowledge routing (engineering_rag.py, shipped configuration),
     from the question alone and with the spec's references, plus its ablations;
  C  B's request, authority and slots with a hybrid lexical and semantic score
     (minishlab/potion-base-8M through model2vec, local): weight 0.2, chosen on development
     data, is the primary setting; 0.5 and 1.0 (semantic only) are reported for reference;
and the EP-03.1 retriever and whole-document BM25 as baselines.
"""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import semantic_hybrid as c  # noqa: E402  (puts the pinned packages and scripts/ on the path)

rag = c.rag
PRIMARY_WEIGHT = 0.2
REFERENCE_WEIGHTS = (0.5, 1.0)


def main() -> int:
    qrels_path, digest, commit, out = Path(sys.argv[1]), sys.argv[2], sys.argv[3], sys.argv[4]
    actual = hashlib.sha256(qrels_path.read_bytes()).hexdigest()
    if actual != digest:
        print(f"refused: {qrels_path} has SHA-256 {actual}, recorded {digest}", file=sys.stderr)
        return 2
    qrels = json.loads(qrels_path.read_text(encoding="utf-8"))["queries"]
    report = rag.evaluate(qrels_path, commit)
    model = c.load_model()
    index = rag.build(commit)
    for weight in (PRIMARY_WEIGHT, *REFERENCE_WEIGHTS):
        hybrid = c.Hybrid(index, model, weight)
        label = "primary" if weight == PRIMARY_WEIGHT else "reference"
        report["systems"][f"C: hybrid w={weight} ({label}), question only"] = c.score(
            hybrid, qrels, False
        )
        if weight == PRIMARY_WEIGHT:
            report["systems"][f"C: hybrid w={weight} + references"] = c.score(hybrid, qrels, True)
    report["sha256"] = actual
    report["network_modules_loaded"] = sorted(
        m for m in sys.modules if m.split(".")[0] in ("requests", "huggingface_hub", "urllib3", "certifi")
    )
    Path(out).write_text(json.dumps(report, indent=1), encoding="utf-8")
    for name, system in report["systems"].items():
        if "governing@1" in system:
            cats = " ".join(
                f"{k} {v['governing@1']:.2f}/{v['recall@5']:.2f}"
                for k, v in system["by_category"].items()
            )
            print(f"{name:46} {system['governing@1']:.3f} / {system['recall@5']:.3f}   {cats}")
        else:
            cats = " ".join(f"{k} {v['contained']:.2f}" for k, v in system["by_category"].items())
            print(f"{name:46} contained {system['governing contained']:.3f}   {cats}")
    print("network modules loaded:", report["network_modules_loaded"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
