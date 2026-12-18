"""EP-03.1 feasibility experiment: hybrid lexical + latent semantic retrieval (LSA).

Standard library only (no model, no download, no dependency): a randomized truncated SVD
of the passages' TF-IDF matrix, built at the indexed commit. A query is folded into the
latent space and each passage scored by its low-rank reconstruction; the result is fused
with the shipped lexical ranking (reciprocal-rank fusion, or a weighted blend). Run from
the repository root:

    python3 -I docs/engineering/ai-engineering/benchmarks/ep031/kit/lsa_hybrid.py QRELS...
"""

from __future__ import annotations

import json
import math
import random
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[6] / "scripts"))
import engineering_rag as rag  # noqa: E402

RANK, OVERSAMPLE, POWER, SEED, RRF_K, BLEND = 96, 8, 1, 7, 60, 0.3


def orthonormal(columns: list[list[float]]) -> list[list[float]]:
    """Modified Gram-Schmidt on a list of column vectors."""
    basis: list[list[float]] = []
    for vector in columns:
        v = list(vector)
        for b in basis:
            dot = sum(x * y for x, y in zip(v, b))
            v = [x - dot * y for x, y in zip(v, b)]
        norm = math.sqrt(sum(x * x for x in v))
        if norm > 1e-9:
            basis.append([x / norm for x in v])
    return basis


class LatentIndex:
    def __init__(self, index: rag.Index) -> None:
        self.index = index
        self.vocab: dict[str, int] = {}
        self.rows: list[dict[int, float]] = []
        for terms in index.terms:
            row = {
                self.vocab.setdefault(t, len(self.vocab)): (1 + math.log(c)) * index.idf[t]
                for t, c in terms.items()
            }
            norm = math.sqrt(sum(w * w for w in row.values())) or 1.0
            self.rows.append({j: w / norm for j, w in row.items()})
        r = RANK + OVERSAMPLE
        rnd = random.Random(SEED)
        omega = [[rnd.gauss(0, 1) for _ in range(r)] for _ in range(len(self.vocab))]
        y = self.a_times(omega, r)
        for _ in range(POWER):
            y = self.a_times(self.at_times(self.columns_to_rows(orthonormal(self.rows_to_columns(y, r))), r), r)
        q_columns = orthonormal(self.rows_to_columns(y, r))
        self.r = len(q_columns)
        self.q = self.columns_to_rows(q_columns)  # passages x r
        self.bt = self.at_times(self.q, self.r)  # vocabulary x r (B transposed)
        btb = [[0.0] * self.r for _ in range(self.r)]
        for row in self.bt:
            for a in range(self.r):
                ra = row[a]
                if ra:
                    target = btb[a]
                    for c in range(self.r):
                        target[c] += ra * row[c]
        self.norms = []
        for qi in self.q:
            proj = [sum(qi[a] * btb[a][c] for a in range(self.r)) for c in range(self.r)]
            self.norms.append(math.sqrt(max(sum(p * x for p, x in zip(proj, qi)), 1e-12)))

    @staticmethod
    def rows_to_columns(rows: list[list[float]], r: int) -> list[list[float]]:
        return [[row[c] for row in rows] for c in range(r)]

    @staticmethod
    def columns_to_rows(columns: list[list[float]]) -> list[list[float]]:
        return [list(values) for values in zip(*columns)]

    def a_times(self, m: list[list[float]], r: int) -> list[list[float]]:
        out = []
        for row in self.rows:
            acc = [0.0] * r
            for j, w in row.items():
                mj = m[j]
                for c in range(r):
                    acc[c] += w * mj[c]
            out.append(acc)
        return out

    def at_times(self, y: list[list[float]], r: int) -> list[list[float]]:
        out = [[0.0] * r for _ in range(len(self.vocab))]
        for row, yi in zip(self.rows, y):
            for j, w in row.items():
                oj = out[j]
                for c in range(r):
                    oj[c] += w * yi[c]
        return out

    def scores(self, query: str) -> list[float]:
        weights = self.index.analyzer.query_weights(query)
        z = [0.0] * self.r
        for term, weight in weights.items():
            j = self.vocab.get(term)
            if j is not None:
                w = weight * self.index.idf[term]
                for c in range(self.r):
                    z[c] += w * self.bt[j][c]
        return [sum(a * b for a, b in zip(qi, z)) / n for qi, n in zip(self.q, self.norms)]


def fused(index: rag.Index, latent: LatentIndex, query: str, mode: str, k: int = 5):
    lexical = index.search(query, k=len(index.passages))
    semantic = latent.scores(query)
    position = {id(p): i for i, p in enumerate(index.passages)}
    order = sorted(range(len(semantic)), key=lambda i: -semantic[i])
    if mode == "lsa":
        return [(semantic[i], index.passages[i]) for i in order[:k]]
    if mode == "rrf":
        fused_scores: dict[int, float] = {}
        for rank, (_, p) in enumerate(lexical):
            fused_scores[position[id(p)]] = 1 / (RRF_K + rank + 1)
        for rank, i in enumerate(order[:200]):
            fused_scores[i] = fused_scores.get(i, 0) + 1 / (RRF_K + rank + 1)
    else:  # weighted blend of max-normalised scores
        top_lexical = lexical[0][0] if lexical else 1.0
        top_semantic = max(semantic) or 1.0
        fused_scores = {i: BLEND * max(semantic[i], 0) / top_semantic for i in order[:200]}
        for score, p in lexical:
            i = position[id(p)]
            fused_scores[i] = fused_scores.get(i, 0) + (1 - BLEND) * score / top_lexical
    best = sorted(fused_scores, key=lambda i: -fused_scores[i])[:k]
    return [(fused_scores[i], index.passages[i]) for i in best]


def main() -> int:
    started = time.time()
    index = rag.build("HEAD")
    latent = LatentIndex(index)
    built = time.time() - started
    report = {"commit": index.commit, "rank": latent.r, "build_seconds": round(built, 1), "systems": {}}
    for mode in ("v3", "lsa", "rrf", "blend"):
        g1 = r5 = n = 0
        for path in sys.argv[1:]:
            for q in json.loads(Path(path).read_text())["queries"]:
                results = index.search(q["query"], 5) if mode == "v3" else fused(index, latent, q["query"], mode)
                grades = [rag.grade(p, q["relevant"], False) == 2 for _, p in results]
                g1 += bool(grades and grades[0])
                r5 += any(grades)
                n += 1
        report["systems"][mode] = {"governing@1": round(g1 / n, 3), "recall@5": round(r5 / n, 3), "queries": n}
    print(json.dumps(report, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
