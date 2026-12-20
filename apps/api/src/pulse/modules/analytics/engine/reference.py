"""An independent reference implementation, for differential testing only.

Plain Python over sorted tuples, with exact ``Fraction`` arithmetic: it shares no
aggregation, rounding or data structure with the Polars engine, so a bug in one is
unlikely to hide in both. It follows the definitions in the ADRs (0028, 0029, 0031, 0038) as
written, slowly; it never runs in production.
"""

from bisect import bisect_right
from collections import Counter, defaultdict
from dataclasses import dataclass
from fractions import Fraction
from itertools import groupby, pairwise
from typing import Any

EDGES = (
    0,
    10**6,
    6 * 10**7,
    6 * 10**8,
    36 * 10**8,
    288 * 10**8,
    864 * 10**8,
    6048 * 10**8,
    25920 * 10**8,
)
FINISHED = {None, "complete"}


@dataclass(frozen=True)
class Event:
    case_id: str
    activity: str
    lifecycle: str | None
    ts: int  # microseconds
    sequence: int
    resource: str | None = None


def quantile(values: list[int], p: Fraction) -> int:
    ordered = sorted(values)
    h = (len(ordered) - 1) * p
    k = int(h)
    upper = ordered[min(k + 1, len(ordered) - 1)]
    return round(ordered[k] + (h - k) * (upper - ordered[k]))  # Fraction: half to even


def distribution(values: list[int]) -> dict[str, Any] | None:
    if not values:
        return None
    histogram = [0] * len(EDGES)
    for value in values:
        histogram[bisect_right(EDGES, value) - 1] += 1
    return {
        "count": len(values),
        "zero": sum(1 for value in values if value == 0),
        "min": min(values),
        "max": max(values),
        "median": quantile(values, Fraction(1, 2)),
        "mean": round(Fraction(sum(values), len(values))),
        "p90": quantile(values, Fraction(9, 10)),
        "p95": quantile(values, Fraction(19, 20)),
        "total": sum(values),
        "histogram": histogram,
    }


def _order(events: list[Event]) -> list[Event]:
    return sorted(events, key=lambda e: (e.case_id.encode(), e.ts, e.sequence))


def case_statuses(
    events: list[Event], end: set[str], start: set[str], *, use_resources: bool
) -> dict[str, tuple[str, str | None, int, int]]:
    """case -> (status, reason, events, span).

    At the last instant, a start that the pairing (``executions``, under the same resource
    policy) makes one execution with a complete at that same instant cannot be the case's
    last event: it is not a candidate (ADR-0038). Every other event there is one.
    """
    started_and_ended_at_once = {
        id(s)
        for _case, _activity, status, s, c in executions(events, use_resources)
        if status == "paired" and s is not None and c is not None and s.ts == c.ts
    }
    out: dict[str, tuple[str, str | None, int, int]] = {}
    for case_id, group in groupby(_order(events), key=lambda e: e.case_id):
        trace = list(group)
        span = trace[-1].ts - trace[0].ts
        if not end:
            out[case_id] = ("undetermined", "no_policy", len(trace), span)
            continue
        last = [
            e
            for e in trace
            if e.ts == trace[-1].ts
            and not (e.lifecycle == "start" and id(e) in started_and_ended_at_once)
        ]
        first = [e for e in trace if e.ts == trace[0].ts]
        ending = [e.activity in end and e.lifecycle in FINISHED for e in last]
        starting = [e.activity in start for e in first]
        if not any(ending):
            out[case_id] = ("open", None, len(trace), span)
        elif start and not any(starting):
            out[case_id] = ("missing_start", None, len(trace), span)
        elif not all(ending):
            out[case_id] = ("undetermined", "tied_last_events", len(trace), span)
        elif start and not all(starting):
            out[case_id] = ("undetermined", "tied_first_events", len(trace), span)
        else:
            out[case_id] = ("complete", None, len(trace), span)
    return out


def transition_values(
    events: list[Event], with_lifecycle: bool
) -> dict[tuple[tuple[str, str | None], tuple[str, str | None]], list[int]]:
    found: dict[Any, list[int]] = defaultdict(list)
    for _case, group in groupby(_order(events), key=lambda e: e.case_id):
        for a, b in pairwise(list(group)):
            key = (
                (a.activity, a.lifecycle if with_lifecycle else None),
                (b.activity, b.lifecycle if with_lifecycle else None),
            )
            found[key].append(b.ts - a.ts)
    return dict(found)


def rework(events: list[Event]) -> dict[tuple[str, str], int]:
    counts = Counter((e.case_id, e.activity) for e in events if e.lifecycle in FINISHED)
    return {key: n for key, n in counts.items() if n > 1}


Row = tuple[str, str, str, Event | None, Event | None]  # case, activity, status, start, complete


def pairing(events: list[Event], use_resources: bool) -> list[tuple[str, str, str, int | None]]:
    """(case, activity, status, duration) per paired execution or unpairable event."""
    return [
        (case_id, activity, status, c.ts - s.ts if s is not None and c is not None else None)
        for case_id, activity, status, s, c in executions(events, use_resources)
    ]


def executions(events: list[Event], use_resources: bool) -> list[Row]:
    """(case, activity, status, start, complete) per paired execution or unpairable event."""
    recorded = {e.activity for e in events if e.lifecycle == "start"}
    rank = {"start": 0, None: 1, "complete": 1}
    relevant = [
        e
        for e in events
        if e.activity in recorded
        and e.lifecycle in {"start", "complete", None, "suspend", "resume"}
    ]
    relevant.sort(
        key=lambda e: (
            e.case_id.encode(),
            e.activity.encode(),
            e.ts,
            rank.get(e.lifecycle, 2),
            e.sequence,
        )
    )
    out: list[Row] = []
    for (case_id, activity), group in groupby(relevant, key=lambda e: (e.case_id, e.activity)):
        trace = list(group)
        interrupted = any(e.lifecycle in {"suspend", "resume"} for e in trace)
        trace = _sequential_at_ties([e for e in trace if e.lifecycle not in {"suspend", "resume"}])
        # Split into clusters by the number of executions open after each event.
        clusters: list[list[Event]] = []
        current: list[Event] = []
        depth = peak = 0
        peaks: list[int] = []
        for e in trace:
            if e.lifecycle == "start":
                current.append(e)
                depth += 1
                peak = max(peak, depth)
            elif depth == 0:
                out.append((case_id, activity, "missing_start", None, e))
            else:
                current.append(e)
                depth -= 1
                if depth == 0:
                    clusters.append(current)
                    peaks.append(peak)
                    current, peak = [], 0
        if current:
            clusters.append(current)
            peaks.append(peak)
        for cluster, cluster_peak in zip(clusters, peaks, strict=True):
            out.extend(
                _resolve(case_id, activity, cluster, cluster_peak, interrupted, use_resources)
            )
    return out


def _sequential_at_ties(trace: list[Event]) -> list[Event]:
    """At one instant: close what is open, then start, then close the rest."""
    out: list[Event] = []
    depth = 0
    instants: dict[int, list[Event]] = defaultdict(list)
    for e in trace:
        instants[e.ts].append(e)
    for ts in sorted(instants):
        here = instants[ts]
        begun = [e for e in here if e.lifecycle == "start"]
        ended = [e for e in here if e.lifecycle != "start"]
        first = ended[: min(depth, len(ended))]
        rest = ended[len(first) :]
        for e in [*first, *begun, *rest]:
            depth = depth + 1 if e.lifecycle == "start" else max(depth - 1, 0)
            out.append(e)
    return out


def _alternating(
    case_id: str, activity: str, events: list[Event], use_resources: bool
) -> list[Row] | None:
    kinds = ["s" if e.lifecycle == "start" else "c" for e in events]
    if "".join(kinds) != ("sc" * len(kinds))[: len(kinds)]:
        return None
    out: list[Row] = []
    for i in range(0, len(events), 2):
        if i + 1 == len(events):
            out.append((case_id, activity, "missing_complete", events[i], None))
        else:
            s, c = events[i], events[i + 1]
            if use_resources and s.resource and c.resource and s.resource != c.resource:
                out += [(case_id, activity, "ambiguous", s, None)]
                out += [(case_id, activity, "ambiguous", None, c)]
            else:
                out.append((case_id, activity, "paired", s, c))
    return out


def _resolve(
    case_id: str,
    activity: str,
    cluster: list[Event],
    peak: int,
    interrupted: bool,
    use_resources: bool,
) -> list[Row]:
    ambiguous: list[Row] = [
        (
            case_id,
            activity,
            "ambiguous",
            e if e.lifecycle == "start" else None,
            None if e.lifecycle == "start" else e,
        )
        for e in cluster
    ]
    if interrupted:
        return ambiguous
    if peak <= 1:
        return _alternating(case_id, activity, cluster, use_resources) or ambiguous
    if not use_resources or any(e.resource is None for e in cluster):
        return ambiguous
    by_resource: dict[str, list[Event]] = defaultdict(list)
    for e in cluster:
        by_resource[e.resource or ""].append(e)
    out: list[Row] = []
    for events in by_resource.values():
        paired = _alternating(case_id, activity, events, use_resources)
        if paired is None:
            return ambiguous
        out += paired
    return out
