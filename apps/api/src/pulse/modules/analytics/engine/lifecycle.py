"""Lifecycle pairing: which start and which complete belong to one execution (ADR-0029).

Only activities with at least one ``start`` event in the log take part: for any other
activity the log records when executions ended, never when they began, so no processing
time exists for it. For those *lifecycle-recorded* activities, within one case:

* Events are taken in time order. At the same instant, completes first close executions
  already open; then starts; then any further completes. An execution cannot end before it
  begins, and one already open ends before another begins at that instant: back-to-back
  executions stay sequential, and a complete written before its own start still pairs
  with it. An event without lifecycle counts as a complete, as in XES.
* A *cluster* runs from a start until every start in it has a complete. With at most one
  execution open at a time, each start pairs with the complete that follows it.
* With two or more open at once, the log does not say which complete ends which start.
  Under ``ResourcePolicy.DISAMBIGUATE`` resources may settle it: if every event of the
  cluster names a resource and each resource's own events alternate start, complete, the
  pairs are made per resource. Otherwise every event of the cluster is **ambiguous**.
* Under ``DISAMBIGUATE``, a start and a complete recorded by two different resources are
  not taken to be one execution: both are ambiguous. Under ``IGNORE`` they pair.
* A ``suspend`` or ``resume`` of the activity in the case makes every cluster of it
  ambiguous: the time between start and complete would include the interruption.
* A complete with no open start is ``missing_start``; a start never completed is
  ``missing_complete``.

No pairing is invented: an event that cannot be paired by these rules has no duration.
Each output row is one paired execution, or one event that could not be paired, so
``2 * paired + missing_start + missing_complete + ambiguous`` equals the start and
complete events of the recorded activities.

**Waiting** before a paired execution is the time from the latest finished execution of
any activity recorded earlier in the case (in canonical order) to its start. With work in
parallel, that earlier completion need not be what the execution waited for; the measure
is the idle time of the case as recorded, not a dependency.
"""

from itertools import groupby
from typing import Any

import polars as pl

from pulse.modules.analytics.engine.config import ResourcePolicy
from pulse.modules.analytics.engine.temporal import finished


class ExecutionStatus:
    PAIRED = "paired"
    MISSING_START = "missing_start"
    MISSING_COMPLETE = "missing_complete"
    AMBIGUOUS = "ambiguous"


class AmbiguityReason:
    OVERLAPPING = "overlapping_executions"
    RESOURCES_DIFFER = "resources_differ"
    INTERRUPTED = "suspended_or_resumed"


_START, _COMPLETE, _INTERRUPTION = 0, 1, 2

EXECUTION_SCHEMA: dict[str, Any] = {
    "case_id": pl.String,
    "activity": pl.String,
    "status": pl.String,
    "reason": pl.String,
    "start_event_id": pl.String,
    "start_sequence": pl.Int64,
    "start_position": pl.Int64,
    "start_ts": pl.Int64,
    "start_resource": pl.String,
    "complete_event_id": pl.String,
    "complete_sequence": pl.Int64,
    "complete_position": pl.Int64,
    "complete_ts": pl.Int64,
    "complete_resource": pl.String,
}

# (kind, position, ts, event_id, resource, source_sequence)
Event = tuple[int, int, int, str, str | None, int]


def recorded_activities(ordered: pl.DataFrame) -> list[str]:
    """Activities with at least one start event, in byte order."""
    names = ordered.filter(pl.col("lifecycle") == "start").get_column("activity").unique().to_list()
    return sorted(names, key=lambda name: name.encode())


def pair_executions(ordered: pl.DataFrame, policy: ResourcePolicy) -> pl.DataFrame:
    """One row per paired execution or unpairable event, in canonical order of its first event."""
    recorded = recorded_activities(ordered)
    rows: list[tuple[Any, ...]] = []
    kind = (
        pl.when(pl.col("lifecycle") == "start")
        .then(pl.lit(_START))
        .when(finished())
        .then(pl.lit(_COMPLETE))
        .otherwise(pl.lit(_INTERRUPTION))
    )
    relevant = (
        ordered.filter(
            pl.col("activity").is_in(recorded)
            & (finished() | pl.col("lifecycle").is_in(["start", "suspend", "resume"]))
        )
        .with_columns(kind.alias("kind"))
        .sort(["case_id", "activity", "ts", "kind", "position"])
        .select(
            "case_id",
            "activity",
            "kind",
            "position",
            "ts",
            "event_id",
            "resource",
            "source_sequence",
        )
    )
    for (case_id, activity), group in groupby(
        relevant.iter_rows(), key=lambda row: (row[0], row[1])
    ):
        events: list[Event] = [(row[2], row[3], row[4], row[5], row[6], row[7]) for row in group]
        rows.extend(_pair_group(case_id, activity, events, policy))
    frame = pl.DataFrame(rows, schema=EXECUTION_SCHEMA, orient="row")
    first = pl.min_horizontal("start_position", "complete_position")
    return frame.sort(first).with_columns(
        (pl.col("complete_ts") - pl.col("start_ts")).alias("duration")
    )


def _row(
    case_id: str,
    activity: str,
    status: str,
    reason: str | None,
    start: Event | None,
    complete: Event | None,
) -> tuple[Any, ...]:
    return (
        case_id,
        activity,
        status,
        reason,
        None if start is None else start[3],
        None if start is None else start[5],
        None if start is None else start[1],
        None if start is None else start[2],
        None if start is None else start[4],
        None if complete is None else complete[3],
        None if complete is None else complete[5],
        None if complete is None else complete[1],
        None if complete is None else complete[2],
        None if complete is None else complete[4],
    )


def _instant_order(events: list[Event]) -> list[Event]:
    """Events in time order, each instant arranged by the rule above.

    ``events`` come sorted by time, then kind (starts first), then source position. Within
    an instant, as many completes as there are executions open go first; then the starts;
    then the remaining completes. Source position keeps its order within each kind.
    """
    ordered: list[Event] = []
    open_count = 0
    for _ts, group in groupby((e for e in events if e[0] != _INTERRUPTION), key=lambda e: e[2]):
        instant = list(group)
        starts = [e for e in instant if e[0] == _START]
        completes = [e for e in instant if e[0] == _COMPLETE]
        closing = min(open_count, len(completes))
        arranged = completes[:closing] + starts + completes[closing:]
        for event in arranged:
            if event[0] == _START:
                open_count += 1
            elif open_count:
                open_count -= 1
        ordered.extend(arranged)
    return ordered


def _pair_group(
    case_id: str, activity: str, events: list[Event], policy: ResourcePolicy
) -> list[tuple[Any, ...]]:
    interrupted = any(event[0] == _INTERRUPTION for event in events)
    events = _instant_order(events)
    out: list[tuple[Any, ...]] = []
    cluster: list[Event] = []
    open_count = 0
    concurrency = 0
    for event in events:
        if event[0] == _INTERRUPTION:
            continue
        if event[0] == _START:
            cluster.append(event)
            open_count += 1
            concurrency = max(concurrency, open_count)
        elif open_count == 0:
            out.append(_row(case_id, activity, ExecutionStatus.MISSING_START, None, None, event))
        else:
            cluster.append(event)
            open_count -= 1
            if open_count == 0:
                out.extend(_resolve(case_id, activity, cluster, concurrency, interrupted, policy))
                cluster, concurrency = [], 0
    if cluster:
        out.extend(_resolve(case_id, activity, cluster, concurrency, interrupted, policy))
    return out


def _ambiguous(
    case_id: str, activity: str, cluster: list[Event], reason: str
) -> list[tuple[Any, ...]]:
    return [
        _row(
            case_id,
            activity,
            ExecutionStatus.AMBIGUOUS,
            reason,
            event if event[0] == _START else None,
            event if event[0] == _COMPLETE else None,
        )
        for event in cluster
    ]


def _sequential(
    case_id: str, activity: str, events: list[Event], policy: ResourcePolicy
) -> list[tuple[Any, ...]] | None:
    """Pairs for events alternating start, complete (a trailing start allowed); else None."""
    out: list[tuple[Any, ...]] = []
    for index in range(0, len(events), 2):
        start = events[index]
        if start[0] != _START:
            return None
        if index + 1 == len(events):
            out.append(_row(case_id, activity, ExecutionStatus.MISSING_COMPLETE, None, start, None))
            break
        complete = events[index + 1]
        if complete[0] != _COMPLETE:
            return None
        if (
            policy is ResourcePolicy.DISAMBIGUATE
            and start[4] is not None
            and complete[4] is not None
            and start[4] != complete[4]
        ):
            out.extend(
                _ambiguous(case_id, activity, [start, complete], AmbiguityReason.RESOURCES_DIFFER)
            )
        else:
            out.append(_row(case_id, activity, ExecutionStatus.PAIRED, None, start, complete))
    return out


def _resolve(
    case_id: str,
    activity: str,
    cluster: list[Event],
    concurrency: int,
    interrupted: bool,
    policy: ResourcePolicy,
) -> list[tuple[Any, ...]]:
    if interrupted:
        return _ambiguous(case_id, activity, cluster, AmbiguityReason.INTERRUPTED)
    if concurrency <= 1:
        paired = _sequential(case_id, activity, cluster, policy)
        if paired is None:  # impossible by construction: a cluster at concurrency 1 alternates
            return _ambiguous(case_id, activity, cluster, AmbiguityReason.OVERLAPPING)
        return paired
    if policy is ResourcePolicy.DISAMBIGUATE and all(event[4] is not None for event in cluster):
        by_resource: dict[str, list[Event]] = {}
        for event in cluster:
            by_resource.setdefault(event[4] or "", []).append(event)
        out: list[tuple[Any, ...]] = []
        for events in by_resource.values():
            paired = _sequential(case_id, activity, events, policy)
            if paired is None:
                return _ambiguous(case_id, activity, cluster, AmbiguityReason.OVERLAPPING)
            out.extend(paired)
        return out
    return _ambiguous(case_id, activity, cluster, AmbiguityReason.OVERLAPPING)


def settled_starts(executions: pl.DataFrame, policy: ResourcePolicy) -> pl.DataFrame:
    """Positions (``position``) of the starts that every order of their instant's events
    pairs with a complete there: at its case's last instant, such a start cannot be the
    last event (ADR-0038). The answer holds for a case's last instant only.

    This is ADR-0038's equivalent form, read from the rows of the written order. That order
    is one of the orders, so only a start it pairs at its instant can qualify, and an
    interrupted activity pairs none. The other orders differ in which of the activity's
    completes at the instant take part, and only ``DISAMBIGUATE`` tells those apart. A
    start paired in the written order is then paired in every order when:

    * every complete of the instant takes part: as many pairs there as completes; or
    * the start names no resource, which pairs only when it is the one start there; or
    * every complete there names the start's resource. With one start, a complete may also
      name none; with several, resources alone separate them, so each must name it.
    """
    at_once = executions.filter(
        (pl.col("status") == ExecutionStatus.PAIRED) & (pl.col("start_ts") == pl.col("complete_ts"))
    ).select(
        "case_id",
        "activity",
        pl.col("start_ts").alias("ts"),
        pl.col("start_position").alias("position"),
        pl.col("start_resource").alias("resource"),
    )
    if policy is ResourcePolicy.IGNORE:
        return at_once.select("position")
    instant = ["case_id", "activity", "ts"]
    starts = (
        executions.filter(pl.col("start_ts").is_not_null())
        .group_by("case_id", "activity", pl.col("start_ts").alias("ts"))
        .agg(pl.len().alias("starts"))
    )
    by = pl.col("complete_resource")
    completes = (
        executions.filter(pl.col("complete_ts").is_not_null())
        .group_by("case_id", "activity", pl.col("complete_ts").alias("ts"))
        .agg(
            pl.len().alias("completes"),
            by.null_count().alias("unnamed"),
            by.min().alias("least"),  # least and greatest are equal when one resource is named
            by.max().alias("greatest"),
        )
    )
    own = pl.col("resource")
    none_named = pl.col("least").is_null()
    only_own = (pl.col("least") == own) & (pl.col("greatest") == own)
    return (
        at_once.with_columns(pl.len().over(instant).alias("pairs"))
        .join(starts, on=instant)
        .join(completes, on=instant)
        .filter(
            (pl.col("pairs") == pl.col("completes"))
            | own.is_null()
            | ((none_named | only_own) & ((pl.col("starts") == 1) | (pl.col("unnamed") == 0)))
        )
        .select("position")
    )


def waiting_times(ordered: pl.DataFrame, executions: pl.DataFrame) -> pl.DataFrame:
    """For each paired execution: the latest earlier finished execution in its case.

    Adds ``previous_event_id``, ``previous_ts`` and ``waiting`` (null when the execution
    is the first thing finished in its case, or is not paired).
    """
    if executions.is_empty():
        return executions.with_columns(
            pl.lit(None, dtype=pl.String).alias("previous_event_id"),
            pl.lit(None, dtype=pl.Int64).alias("previous_sequence"),
            pl.lit(None, dtype=pl.Int64).alias("previous_ts"),
            pl.lit(None, dtype=pl.Int64).alias("waiting"),
        )
    completions = ordered.filter(finished()).select(
        "case_id",
        pl.col("position").alias("previous_position"),
        pl.col("ts").alias("previous_ts"),
        pl.col("event_id").alias("previous_event_id"),
        pl.col("source_sequence").alias("previous_sequence"),
    )
    paired = (
        executions.with_row_index("_row")
        .filter(pl.col("status") == ExecutionStatus.PAIRED)
        .select("_row", "case_id", "start_position", "complete_event_id")
        .sort("start_position")
    )

    def before(frame: pl.DataFrame, position: str) -> pl.DataFrame:
        return frame.sort(position).join_asof(
            completions,
            left_on=position,
            right_on="previous_position",
            by="case_id",
            strategy="backward",
            allow_exact_matches=False,
            check_sortedness=False,
        )

    first = before(paired, "start_position")
    # The latest earlier completion can be the execution's own complete, when both share
    # an instant and the source wrote the complete first; then the one before it counts.
    own = first.filter(pl.col("previous_event_id") == pl.col("complete_event_id"))
    others = first.filter(
        pl.col("previous_event_id").is_null()
        | (pl.col("previous_event_id") != pl.col("complete_event_id"))
    )
    if not own.is_empty():
        again = before(
            own.select(
                "_row",
                "case_id",
                "start_position",
                "complete_event_id",
                pl.col("previous_position").alias("_own"),
            ),
            "_own",
        ).drop("_own")
        others = pl.concat([others, again.select(others.columns)])
    found = others.select("_row", "previous_event_id", "previous_sequence", "previous_ts")
    return (
        executions.with_row_index("_row")
        .join(found, on="_row", how="left")
        .sort("_row")
        .drop("_row")
        .with_columns((pl.col("start_ts") - pl.col("previous_ts")).alias("waiting"))
    )
