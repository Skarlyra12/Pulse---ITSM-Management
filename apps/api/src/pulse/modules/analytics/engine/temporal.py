"""Temporal facts read from events in canonical order (ADR-0028).

* **Canonical order** is the discovery engine's: case (by UTF-8 bytes), then timestamp,
  then source position. Records out of time order in the source are put in time order, so
  every interval below is between an earlier and a later event: never negative.
* **Inter-event elapsed time** is the time from an event to the next event of the same
  case, for each adjacent pair: exactly the pairs a directly-follows transition counts.
  Two events at the same instant are 0 apart. It is the time *between observations*, not
  the time an activity took.
* **Observed case span** is the time from a case's first event to its last. A case still
  running when the log was extracted spans only what was observed.
* **Completeness** is decided by a declared policy (``CompletionPolicy``); the last event
  is never taken as proof that the business process finished. At the last instant, a start
  that every order of the instant's events pairs with a complete there cannot be last
  (ADR-0038): the order in which the source wrote them never decides a status.
* **Executions** are events without lifecycle or with lifecycle ``complete`` (the XES
  default). Rework is an activity executed more than once in a case.
"""

import polars as pl

from pulse.modules.analytics.engine.config import CompletionPolicy, ModelInput, Projection

INPUT_SCHEMA: dict[str, pl.DataType] = {
    "case_id": pl.String(),
    "activity": pl.String(),
    "lifecycle": pl.String(),
    "timestamp": pl.Datetime("us", "UTC"),
    "source_sequence": pl.Int64(),
    "event_id": pl.String(),
    "resource": pl.String(),
}
CANONICAL_ORDER = ["case_id", "timestamp", "source_sequence"]


class CaseStatus:
    COMPLETE = "complete"
    OPEN = "open"  # its last event is not a finished end activity: right-censored or abandoned
    MISSING_START = "missing_start"  # its first event is not a declared start activity
    UNDETERMINED = "undetermined"  # no policy, or tied events at a boundary decide it

    ALL = (COMPLETE, OPEN, MISSING_START, UNDETERMINED)


class ModelMismatchError(Exception):
    """The events do not reproduce the model's transitions: they are not its events."""


def finished() -> pl.Expr:
    """An event that records a finished execution."""
    return pl.col("lifecycle").is_null() | (pl.col("lifecycle") == "complete")


def order_events(events: pl.DataFrame) -> pl.DataFrame:
    """Canonical order, with each event's position in it and its time in microseconds."""
    missing = [name for name in INPUT_SCHEMA if name not in events.columns]
    if missing:
        raise ValueError(f"missing event columns: {', '.join(missing)}")
    return (
        events.select(list(INPUT_SCHEMA))
        .sort(CANONICAL_ORDER, maintain_order=True)
        .with_columns(
            pl.int_range(pl.len(), dtype=pl.Int64).alias("position"),
            pl.col("timestamp").dt.epoch("us").alias("ts"),
        )
    )


def case_observations(
    ordered: pl.DataFrame, policy: CompletionPolicy, settled_starts: pl.DataFrame | None = None
) -> pl.DataFrame:
    """One row per case, in case order: its boundary events, observed span and status.

    With a policy, a case is checked at both ends. When several events share the last
    (or first) timestamp, the order between them is unknown: if they disagree about the
    check, the case is ``undetermined`` rather than guessed.

    ``settled_starts`` holds the ``position`` of each start that the result's lifecycle
    pairing joins to a complete at the same instant in every order of that instant's
    events. Such a start cannot be the case's last event, so it is not a candidate at the
    last instant (ADR-0038); it still counts everywhere else. Every other event at the last
    instant is a candidate, a start that only some orders pair included.
    """
    if settled_starts is not None and not settled_starts.is_empty():
        ordered = ordered.join(
            settled_starts.select("position", pl.lit(value=True).alias("_settled")),
            on="position",
            how="left",
            maintain_order="left",
        )
        candidate = pl.col("_settled").is_null()
    else:
        candidate = pl.lit(value=True)
    ts = pl.col("ts")
    at_last = (ts == ts.last()) & candidate
    at_first = ts == ts.first()
    is_end = pl.col("activity").is_in(list(policy.end_activities)) & finished()
    is_start = pl.col("activity").is_in(list(policy.start_activities))
    cases = ordered.group_by("case_id", maintain_order=True).agg(
        pl.len().alias("events"),
        pl.col("event_id").first().alias("first_event_id"),
        pl.col("source_sequence").first().alias("first_sequence"),
        pl.col("activity").first().alias("first_activity"),
        ts.first().alias("first_ts"),
        pl.col("event_id").last().alias("last_event_id"),
        pl.col("source_sequence").last().alias("last_sequence"),
        pl.col("activity").last().alias("last_activity"),
        ts.last().alias("last_ts"),
        at_last.sum().alias("_at_last"),
        (at_last & is_end).sum().alias("_ends_at_last"),
        at_first.sum().alias("_at_first"),
        (at_first & is_start).sum().alias("_starts_at_first"),
    )
    if not policy.declared:
        status = pl.lit(CaseStatus.UNDETERMINED)
        reason = pl.lit("no_policy")
    else:
        end_no = pl.col("_ends_at_last") == 0
        end_unknown = (pl.col("_ends_at_last") > 0) & (pl.col("_ends_at_last") < pl.col("_at_last"))
        if policy.start_activities:
            start_no = pl.col("_starts_at_first") == 0
            start_unknown = (pl.col("_starts_at_first") > 0) & (
                pl.col("_starts_at_first") < pl.col("_at_first")
            )
        else:
            start_no = start_unknown = pl.lit(value=False)
        status = (
            pl.when(end_no)
            .then(pl.lit(CaseStatus.OPEN))
            .when(start_no)
            .then(pl.lit(CaseStatus.MISSING_START))
            .when(end_unknown | start_unknown)
            .then(pl.lit(CaseStatus.UNDETERMINED))
            .otherwise(pl.lit(CaseStatus.COMPLETE))
        )
        reason = (
            pl.when(end_no | start_no)
            .then(pl.lit(None, dtype=pl.String))
            .when(end_unknown)
            .then(pl.lit("tied_last_events"))
            .when(start_unknown)
            .then(pl.lit("tied_first_events"))
            .otherwise(pl.lit(None, dtype=pl.String))
        )
    return cases.with_columns(
        (pl.col("last_ts") - pl.col("first_ts")).alias("span"),
        status.alias("status"),
        reason.alias("status_reason"),
    ).drop("_at_last", "_ends_at_last", "_at_first", "_starts_at_first")


def node_keys(ordered: pl.DataFrame, model: ModelInput) -> pl.DataFrame:
    """Each event's model node, by the model's projection. Every event must have one."""
    nodes = pl.DataFrame(
        {
            "activity": [node.activity for node in model.nodes],
            "_node_lifecycle": [node.lifecycle for node in model.nodes],
            "node": [str(node.id) for node in model.nodes],
        },
        schema={"activity": pl.String, "_node_lifecycle": pl.String, "node": pl.String},
    )
    key = (
        pl.col("lifecycle")
        if model.projection is Projection.ACTIVITY_LIFECYCLE
        else pl.lit(None, dtype=pl.String)
    )
    keyed = ordered.with_columns(key.alias("_node_lifecycle")).join(
        nodes,
        on=["activity", "_node_lifecycle"],
        how="left",
        nulls_equal=True,
        maintain_order="left",
    )
    unmatched = keyed.get_column("node").null_count()
    if unmatched:
        raise ModelMismatchError(f"{unmatched} events have no node in the model")
    return keyed.drop("_node_lifecycle")


def transition_pairs(keyed: pl.DataFrame, model: ModelInput) -> pl.DataFrame:
    """Adjacent pairs within each case, each with the model edge it is counted under."""
    case = pl.col("case_id")
    pairs = (
        keyed.select(
            case,
            pl.col("node").alias("source_node"),
            pl.col("node").shift(-1).alias("target_node"),
            pl.col("event_id").alias("source_event_id"),
            pl.col("event_id").shift(-1).alias("target_event_id"),
            (pl.col("ts").shift(-1) - pl.col("ts")).alias("elapsed"),
            case.shift(-1).alias("_next_case"),
        )
        .filter(pl.col("_next_case") == case)
        .drop("_next_case")
    )
    edges = pl.DataFrame(
        {
            "source_node": [str(edge.source) for edge in model.edges],
            "target_node": [str(edge.target) for edge in model.edges],
            "edge": [str(edge.id) for edge in model.edges],
            "edge_position": [edge.position for edge in model.edges],
        },
        schema={
            "source_node": pl.String,
            "target_node": pl.String,
            "edge": pl.String,
            "edge_position": pl.Int64,
        },
    )
    joined = pairs.join(edges, on=["source_node", "target_node"], how="left", maintain_order="left")
    unmatched = joined.get_column("edge").null_count()
    if unmatched:
        raise ModelMismatchError(f"{unmatched} adjacent pairs have no transition in the model")
    return joined


def execution_counts(ordered: pl.DataFrame) -> pl.DataFrame:
    """Executions of each activity in each case: (case_id, activity, executions)."""
    return (
        ordered.filter(finished())
        .group_by("case_id", "activity", maintain_order=True)
        .agg(pl.len().alias("executions"))
    )


def data_quality(ordered: pl.DataFrame) -> dict[str, int]:
    """Facts that qualify every duration: ties, look-alike events and single-event cases."""
    tied = (
        ordered.group_by("case_id", "ts")
        .agg(pl.len().alias("n"))
        .filter(pl.col("n") > 1)
        .get_column("n")
        .sum()
    )
    duplicates = (
        ordered.group_by("case_id", "activity", "lifecycle", "ts", "resource")
        .agg(pl.len().alias("n"))
        .filter(pl.col("n") > 1)
        .select((pl.col("n") - 1).sum())
        .item()
    )
    return {
        "events_at_shared_instants": int(tied or 0),
        "duplicate_looking_events": int(duplicates or 0),
    }
