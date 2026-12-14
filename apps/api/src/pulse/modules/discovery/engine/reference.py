"""An independent reference implementation, for differential testing only.

Plain Python loops over sorted tuples: it shares no aggregation logic, data structure or
identity code with the Polars engine, so a bug in one is unlikely to hide in both. It is
small enough to check by reading, and slow; it never runs in production.
"""

from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime
from itertools import groupby

Key = tuple[str, str | None]


@dataclass(frozen=True)
class ReferenceEvent:
    case_id: str
    activity: str
    lifecycle: str | None
    timestamp: datetime
    source_sequence: int


@dataclass(frozen=True)
class ReferenceResult:
    events: int
    cases: int
    # node key -> (occurrences, distinct cases, starts, ends)
    nodes: dict[Key, tuple[int, int, int, int]]
    # (source key, target key) -> (occurrences, distinct cases)
    edges: dict[tuple[Key, Key], tuple[int, int]]


def reference_dfg(events: Iterable[ReferenceEvent], *, keep_lifecycle: bool) -> ReferenceResult:
    ordered = sorted(
        events, key=lambda e: (e.case_id.encode("utf-8"), e.timestamp, e.source_sequence)
    )
    occurrences: dict[Key, int] = defaultdict(int)
    node_cases: dict[Key, set[str]] = defaultdict(set)
    starts: dict[Key, int] = defaultdict(int)
    ends: dict[Key, int] = defaultdict(int)
    pairs: dict[tuple[Key, Key], int] = defaultdict(int)
    pair_cases: dict[tuple[Key, Key], set[str]] = defaultdict(set)
    case_count = 0
    for case_id, group in groupby(ordered, key=lambda e: e.case_id):
        case_count += 1
        trace = [(e.activity, e.lifecycle if keep_lifecycle else None) for e in group]
        starts[trace[0]] += 1
        ends[trace[-1]] += 1
        for key in trace:
            occurrences[key] += 1
            node_cases[key].add(case_id)
        for index in range(len(trace) - 1):
            pair = (trace[index], trace[index + 1])
            pairs[pair] += 1
            pair_cases[pair].add(case_id)
    return ReferenceResult(
        events=len(ordered),
        cases=case_count,
        nodes={
            key: (count, len(node_cases[key]), starts.get(key, 0), ends.get(key, 0))
            for key, count in occurrences.items()
        },
        edges={pair: (count, len(pair_cases[pair])) for pair, count in pairs.items()},
    )
