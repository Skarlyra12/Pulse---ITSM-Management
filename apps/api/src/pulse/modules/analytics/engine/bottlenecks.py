"""Bottleneck indicators: transitions ranked by a stated statistic (ADR-0031).

A ranking is derived from stored transition statistics on request, like a graph view
from a stored model; it is never stored. It is a list of places to look, ordered by how
long cases were observed to take there. It does not show why, or that any activity or
team caused the delay.

* **Statistic:** the median elapsed time by default; also p90, p95, the mean, or the
  total (all elapsed time summed: where the most case time passed).
* **Minimum samples:** transitions with fewer pairs than ``min_samples`` are left out and
  counted, so a single slow pair cannot top the list.
* **Order:** the statistic, highest first; then more pairs first; then the model's
  canonical order. Equal values share a rank (1, 2, 2, 4) and are marked as ties.
"""

import uuid
from dataclasses import dataclass

STATISTICS = ("median", "p90", "p95", "mean", "total")
DEFAULT_STATISTIC = "median"
DEFAULT_MIN_SAMPLES = 5


@dataclass(frozen=True)
class Candidate:
    edge_id: uuid.UUID
    position: int
    pairs: int
    value: int


@dataclass(frozen=True)
class Ranked:
    rank: int
    tied: bool
    candidate: Candidate


@dataclass(frozen=True)
class Ranking:
    statistic: str
    min_samples: int
    ranked: tuple[Ranked, ...]
    below_min_samples: int


def rank(candidates: list[Candidate], statistic: str, min_samples: int) -> Ranking:
    if statistic not in STATISTICS:
        raise ValueError(f"unknown statistic {statistic!r}")
    if min_samples < 1:
        raise ValueError("min_samples must be at least 1")
    kept = sorted(
        (c for c in candidates if c.pairs >= min_samples),
        key=lambda c: (-c.value, -c.pairs, c.position),
    )
    ranked: list[Ranked] = []
    for index, candidate in enumerate(kept):
        same_as_previous = index > 0 and kept[index - 1].value == candidate.value
        place = ranked[-1].rank if same_as_previous else index + 1
        tied = (index > 0 and kept[index - 1].value == candidate.value) or (
            index + 1 < len(kept) and kept[index + 1].value == candidate.value
        )
        ranked.append(Ranked(place, tied, candidate))
    return Ranking(statistic, min_samples, tuple(ranked), len(candidates) - len(kept))
