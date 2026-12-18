"""EP-03.2 arm C: hybrid lexical and semantic retrieval with minishlab/potion-base-8M.

Runs entirely locally, inside the sandbox, with the system Python 3.9: the pinned wheels and
the pinned model revision are unpacked under dist/ep032/ by fetch_artifacts.sh (hashes in
embeddings-lock.json). The model is loaded with model2vec's own StaticModel, from local
files, the way model2vec.hf_utils.load_pretrained does for a local folder, but without
importing its hub module (which loads `requests`; nothing here touches the network).

The semantic side only replaces the word-match score: each passage's score is
    factor(passage) * ((1 - w) * bm25 / max bm25 + w * max(cosine, 0) / max cosine)
where factor is the shipped retriever's authority, document evidence, topic, routing and
named-source weight, and the slots are assembled by the shipped code. Run from the repo root:

    python3 -I docs/engineering/ai-engineering/benchmarks/ep032/kit/semantic_hybrid.py QRELS...
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[6]
EXPERIMENT = ROOT / "dist" / "ep032"
sys.path[:0] = [str(EXPERIMENT / "site"), str(EXPERIMENT / "src"), str(ROOT / "scripts")]
import numpy as np  # noqa: E402
import safetensors  # noqa: E402
from model2vec.model import StaticModel  # noqa: E402
from tokenizers import Tokenizer  # noqa: E402

import engineering_rag as rag  # noqa: E402

WEIGHTS = (0.2, 0.35, 0.5, 0.65, 0.8, 1.0)


def load_model(folder: Path = EXPERIMENT / "model") -> StaticModel:
    """model2vec's local loading path (hf_utils.load_pretrained for a folder), minus the hub."""
    tensors = safetensors.safe_open(str(folder / "model.safetensors"), framework="numpy")
    names = list(tensors.keys())
    return StaticModel(
        vectors=tensors.get_tensor("embeddings"),
        tokenizer=Tokenizer.from_file(str(folder / "tokenizer.json")),
        weights=tensors.get_tensor("weights") if "weights" in names else None,
        token_mapping=tensors.get_tensor("mapping") if "mapping" in names else None,
        config=json.loads((folder / "config.json").read_text()),
    )


class Hybrid:
    def __init__(self, index: rag.Index, model: StaticModel, weight: float) -> None:
        self.index, self.model, self.weight = index, model, weight
        texts = [" ".join(x for x in (p.title, p.context, p.text) if x) for p in index.passages]
        self.vectors = model.encode(texts, use_multiprocessing=False)

    def search(self, query: str, k: int = 5, references: Any = ()) -> list[Any]:
        index = self.index
        words = index.analyzer.query_weights(query, expand=index.config.thesaurus != "none")
        request = index.request(query, references)
        documents = index.document_scores(words, None) if index.config.documents else {}
        cosine = self.vectors @ self.model.encode([query], use_multiprocessing=False)[0]
        lexical: dict[int, float] = {}
        for i, passage in enumerate(index.passages):
            if passage.kind == "structure":
                if "structure" not in request.routed:
                    continue
                average = index.path_average
            else:
                average = index.average
            lexical[i] = index._bm25(words, index.terms[i], index.lengths[i], average, index.idf)
        top_lexical = max(lexical.values(), default=0.0) or 1.0
        top_cosine = max((float(cosine[i]) for i in lexical), default=0.0) or 1.0
        scored = []
        for i, score in lexical.items():
            raw = (1 - self.weight) * score / top_lexical
            raw += self.weight * max(float(cosine[i]), 0.0) / top_cosine
            if raw > 0:
                passage = index.passages[i]
                scored.append((raw * index.factor(passage, documents, request), passage))
        scored.sort(key=lambda item: (-item[0], item[1].path, item[1].start))
        return index.assemble(scored, documents, request, k)


def score(system: Any, qrels: list[dict[str, Any]], named: bool) -> dict[str, Any]:
    rows = []
    for query in qrels:
        refs = rag.references_of(query) if named else []
        results = system.search(query["query"], 5, references=refs)
        grades = [rag.grade(p, query["relevant"], False) == 2 for _, p in results]
        first = next((i for i, g in enumerate(grades) if g), None)
        rows.append({"id": query["id"], "category": rag.category(query),
                     "governing_rank": None if first is None else first + 1})
    count = len(rows)
    return {
        "governing@1": round(sum(r["governing_rank"] == 1 for r in rows) / count, 3),
        "recall@5": round(sum(r["governing_rank"] is not None for r in rows) / count, 3),
        "by_category": rag.by_category(qrels, rows),
        "queries": rows,
    }


def main() -> int:
    started = time.time()
    model = load_model()
    index = rag.build("HEAD")
    loaded = time.time() - started
    qrels = [q for path in sys.argv[1:] for q in json.loads(Path(path).read_text())["queries"]]
    report: dict[str, Any] = {"commit": index.commit, "queries": len(qrels), "systems": {}}
    for weight in WEIGHTS:
        hybrid = Hybrid(index, model, weight)
        report["systems"][f"C: hybrid w={weight}"] = score(hybrid, qrels, False)
    report["seconds_to_load_and_index"] = round(loaded, 2)
    report["network_modules_loaded"] = sorted(
        m for m in sys.modules if m.split(".")[0] in ("requests", "huggingface_hub", "urllib3", "certifi")
    )
    print(json.dumps({k: v for k, v in report.items() if k != "systems"}, indent=1))
    for name, system in report["systems"].items():
        cats = " ".join(
            f"{k}:{v['governing@1']:.2f}/{v['recall@5']:.2f}" for k, v in system["by_category"].items()
        )
        print(f"{name:20} G@1 {system['governing@1']:.3f} G@5 {system['recall@5']:.3f}  [{cats}]")
    return 0


if __name__ == "__main__":
    sys.exit(main())
