"""Directly-follows graph discovery on Polars (ADR-0017, ADR-0018).

Semantics, for events in canonical order (case_id in byte order, then timestamp, then
source_sequence):

* every event is one occurrence of its projected node;
* every pair of adjacent events *within one case* is one transition; no transition ever
  crosses a case boundary;
* a case's first and last events are its observed start and end. They are the edges of
  what the log recorded, not necessarily where the business process began or ended.

Repeated activities, self-loops, rework loops, single-event cases and disconnected parts
are kept as observed. Nothing about concurrency, choice or causality is inferred.

Cost: ordering is O(N log N); aggregation is O(N) with hash grouping; memory is O(N) for
the input frame plus O(V + E) for the result.
"""

import polars as pl

from pulse.modules.discovery.engine.model import (
    ActivityNode,
    DiscoveryConfig,
    GraphLimitExceededError,
    Limits,
    ProcessGraph,
    Projection,
    TransitionEdge,
    edge_id,
    node_id,
    node_sort_key,
)

INPUT_SCHEMA: dict[str, pl.DataType] = {
    "case_id": pl.String(),
    "activity": pl.String(),
    "lifecycle": pl.String(),
    "timestamp": pl.Datetime("us", "UTC"),
    "source_sequence": pl.Int64(),
}
CANONICAL_ORDER = ["case_id", "timestamp", "source_sequence"]


def order_events(events: pl.DataFrame) -> pl.DataFrame:
    """Canonical order. Polars compares strings by their UTF-8 bytes, like collation "C"."""
    missing = [name for name in INPUT_SCHEMA if name not in events.columns]
    if missing:
        raise ValueError(f"missing event columns: {', '.join(missing)}")
    return events.select(list(INPUT_SCHEMA)).sort(CANONICAL_ORDER, maintain_order=True)


def discover(
    events: pl.DataFrame, config: DiscoveryConfig, limits: Limits | None = None
) -> ProcessGraph:
    return discover_ordered(order_events(events), config, limits)


def discover_ordered(
    ordered: pl.DataFrame, config: DiscoveryConfig, limits: Limits | None = None
) -> ProcessGraph:
    """Discovery on a frame already in canonical order (``order_events``)."""
    lifecycle = (
        pl.col("lifecycle")
        if config.projection is Projection.ACTIVITY_LIFECYCLE
        else pl.lit(None, dtype=pl.String())
    )
    case = pl.col("case_id")
    projected = ordered.select(
        case,
        pl.col("activity"),
        lifecycle.alias("lifecycle"),
        case.ne_missing(case.shift(1)).alias("is_start"),
        case.ne_missing(case.shift(-1)).alias("is_end"),
    )

    node_rows = (
        projected.group_by("activity", "lifecycle")
        .agg(
            pl.len().alias("occurrences"),
            case.n_unique().alias("cases"),
            pl.col("is_start").sum().alias("starts"),
            pl.col("is_end").sum().alias("ends"),
        )
        .rows(named=True)
    )
    if limits is not None and len(node_rows) > limits.max_activities:
        raise GraphLimitExceededError("activities", limits.max_activities, len(node_rows))

    edge_rows = (
        projected.with_columns(
            pl.col("activity").shift(-1).alias("next_activity"),
            pl.col("lifecycle").shift(-1).alias("next_lifecycle"),
            case.shift(-1).alias("next_case"),
        )
        .filter(pl.col("next_case") == case)
        .group_by("activity", "lifecycle", "next_activity", "next_lifecycle")
        .agg(pl.len().alias("occurrences"), case.n_unique().alias("cases"))
        .rows(named=True)
    )
    if limits is not None and len(edge_rows) > limits.max_transitions:
        raise GraphLimitExceededError("transitions", limits.max_transitions, len(edge_rows))

    ids = {
        (row["activity"], row["lifecycle"]): node_id(
            config.projection, row["activity"], row["lifecycle"]
        )
        for row in node_rows
    }
    node_rows.sort(key=lambda row: node_sort_key(row["activity"], row["lifecycle"]))
    nodes = tuple(
        ActivityNode(
            id=ids[(row["activity"], row["lifecycle"])],
            activity=row["activity"],
            lifecycle=row["lifecycle"],
            occurrences=row["occurrences"],
            cases=row["cases"],
            starts=row["starts"],
            ends=row["ends"],
        )
        for row in node_rows
    )
    edge_rows.sort(
        key=lambda row: (
            node_sort_key(row["activity"], row["lifecycle"]),
            node_sort_key(row["next_activity"], row["next_lifecycle"]),
        )
    )
    edges = []
    for row in edge_rows:
        source = ids[(row["activity"], row["lifecycle"])]
        target = ids[(row["next_activity"], row["next_lifecycle"])]
        edges.append(
            TransitionEdge(
                id=edge_id(source, target),
                source=source,
                target=target,
                occurrences=row["occurrences"],
                cases=row["cases"],
            )
        )
    return ProcessGraph(
        config=config,
        events=projected.height,
        cases=projected.get_column("case_id").n_unique(),
        nodes=nodes,
        edges=tuple(edges),
    )
