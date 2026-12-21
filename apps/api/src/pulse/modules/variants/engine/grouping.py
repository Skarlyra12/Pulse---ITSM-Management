"""Cases grouped into variants: steps, sequences, same-instant order and ranking (ADR-0039).

A step is an event that records a completion. A case's sequence is its steps' activities by
timestamp, then source position, and a variant is the set of cases with one sequence. Names
become numbers in byte order as early as possible, so comparing two lists of numbers compares
the names, and the text of an event is held only until its number is known.

Cost: one sort of the steps, O(N log N), and one of the distinct sequences; everything else is
O(N). Every order in the result comes from an explicit sort or from a grouping that keeps the
order of its sorted input, never from the order of the events as they were handed in.
"""

from dataclasses import dataclass
from typing import Any

import polars as pl

ALGORITHM = "variant-grouping"
# Bump on any change that can alter a result: it is part of every result's identity.
ALGORITHM_VERSION = "1.0.0"
SCHEMA_VERSION = 1

# The two rules of ADR-0039 that another version could offer a choice of.
CONFIG: dict[str, str] = {"same_instant": "source_order", "step_rule": "completed"}

INPUT_COLUMNS = ("case_id", "activity", "lifecycle", "timestamp", "source_sequence")

# The result tables: the columns of ``variant_activity``, ``variant`` and ``variant_case`` in
# the order in which those are defined, without the grouping's ID.
ACTIVITY_SCHEMA: dict[str, pl.DataType] = {
    "number": pl.Int32(),
    "activity": pl.String(),
    "steps": pl.Int64(),
    "other_events": pl.Int64(),
}
VARIANT_SCHEMA: dict[str, pl.DataType] = {
    "number": pl.Int32(),
    "position": pl.Int32(),
    "rank": pl.Int32(),
    "tied": pl.Boolean(),
    "cases": pl.Int32(),
    "order_dependent_cases": pl.Int32(),
    "step_count": pl.Int32(),
    "first_activity": pl.Int32(),
    "last_activity": pl.Int32(),
    "steps": pl.List(pl.Int32()),
}
CASE_SCHEMA: dict[str, pl.DataType] = {
    "case_id": pl.String(),
    "variant_number": pl.Int32(),
    "started_us": pl.Int64(),
    "ended_us": pl.Int64(),
    "other_events": pl.Int32(),
    "instants": pl.List(pl.Int32()),
}


@dataclass(frozen=True)
class GroupingTotals:
    """The counts of one grouping, named as the columns of ``variant_grouping``."""

    events: int
    steps: int
    other_events: dict[str, int]  # events that are not steps, by lifecycle value
    cases: int
    cases_with_steps: int
    cases_with_other_events: int
    order_dependent_cases: int
    variants: int
    activities: int

    def canonical(self) -> dict[str, Any]:
        return {
            "events": self.events,
            "steps": self.steps,
            "other_events": self.other_events,
            "cases": self.cases,
            "cases_with_steps": self.cases_with_steps,
            "cases_with_other_events": self.cases_with_other_events,
            "order_dependent_cases": self.order_dependent_cases,
            "variants": self.variants,
            "activities": self.activities,
        }


@dataclass(frozen=True, eq=False)
class Grouping:
    """One result. Every frame is in primary-key order."""

    totals: GroupingTotals
    activities: pl.DataFrame  # ACTIVITY_SCHEMA, by number
    variants: pl.DataFrame  # VARIANT_SCHEMA, by number
    cases: pl.DataFrame  # CASE_SCHEMA, by case ID in UTF-8 byte order


def group(events: pl.DataFrame) -> Grouping:
    """The variants of an event log, whatever the order of its rows.

    ``events`` has the columns of ``event_logs.service.read_trace_events``: case, activity,
    lifecycle (or null), timestamp and source position.
    """
    missing = [name for name in INPUT_COLUMNS if name not in events.columns]
    if missing:
        raise ValueError(f"missing event columns: {', '.join(missing)}")
    is_step = pl.col("lifecycle").is_null() | (pl.col("lifecycle") == "complete")
    # Rebinding lets go of the caller's frame, if the caller did not keep it.
    events = events.select(
        "case_id",
        "activity",
        "lifecycle",
        pl.col("timestamp").dt.epoch("us").alias("ts"),
        "source_sequence",
        is_step.alias("is_step"),
    )
    event_count = events.height
    others = (
        events.filter(~pl.col("is_step")).group_by("lifecycle").agg(pl.len()).sort("lifecycle")
    )
    activities = _activities(events)
    observed = _observed_cases(events)
    steps = _ordered_steps(events, activities, observed)
    del events

    sequences = _sequences(steps)
    instants = _instants(steps, sequences)
    step_count = steps.height
    del steps

    variants, assigned = _variants(sequences)
    del sequences
    cases = _in_schema(
        observed.join(assigned, on="case", how="left")
        .join(instants, on="case", how="left")
        .sort("case"),
        CASE_SCHEMA,
    )
    totals = GroupingTotals(
        events=event_count,
        steps=step_count,
        other_events={str(value): int(count) for value, count in others.iter_rows()},
        cases=cases.height,
        cases_with_steps=assigned.height,
        cases_with_other_events=cases.filter(pl.col("other_events") > 0).height,
        order_dependent_cases=instants.height,
        variants=variants.height,
        activities=activities.height,
    )
    return Grouping(totals, activities, variants, cases)


def _in_schema(frame: pl.DataFrame, schema: dict[str, pl.DataType]) -> pl.DataFrame:
    """Exactly the columns of a result table. A number that does not fit its type raises."""
    return frame.select(pl.col(name).cast(dtype) for name, dtype in schema.items())


def _activities(events: pl.DataFrame) -> pl.DataFrame:
    """Every activity of the log, numbered in UTF-8 byte order, which is how Polars sorts text."""
    return _in_schema(
        events.group_by("activity")
        .agg(
            pl.col("is_step").sum().alias("steps"),
            (~pl.col("is_step")).sum().alias("other_events"),
        )
        .sort("activity")
        .with_row_index("number", offset=1),
        ACTIVITY_SCHEMA,
    )


def _observed_cases(events: pl.DataFrame) -> pl.DataFrame:
    """Every case, with its place in byte order (``case``) and what all of its events show."""
    return (
        events.group_by("case_id")
        .agg(
            pl.col("ts").min().alias("started_us"),
            pl.col("ts").max().alias("ended_us"),
            (~pl.col("is_step")).sum().alias("other_events"),
        )
        .sort("case_id")
        .with_row_index("case")
    )


def _ordered_steps(
    events: pl.DataFrame, activities: pl.DataFrame, observed: pl.DataFrame
) -> pl.DataFrame:
    """The steps as numbers, by case, timestamp and source position (ADR-0014).

    ``mixed`` marks a step at the instant of the step before it, with another activity. An
    instant holds two different activities exactly when one of its steps is marked.
    """
    numbered = (
        events.filter(pl.col("is_step"))
        .select("case_id", "activity", "ts", "source_sequence")
        .join(activities.select("activity", "number"), on="activity", how="inner")
        .drop("activity")
        .join(observed.select("case_id", "case"), on="case_id", how="inner")
        .drop("case_id")
    )
    return (
        numbered.sort("case", "ts", "source_sequence")
        .drop("source_sequence")
        .with_columns(
            (
                (pl.col("case") == pl.col("case").shift(1))
                & (pl.col("ts") == pl.col("ts").shift(1))
                & (pl.col("number") != pl.col("number").shift(1))
            )
            .fill_null(value=False)
            .alias("mixed")
        )
    )


def _sequences(steps: pl.DataFrame) -> pl.DataFrame:
    """One row per case with a step: its activities in order, and whether order decided them."""
    return steps.group_by("case", maintain_order=True).agg(
        pl.col("number").alias("steps"),
        pl.col("mixed").any().alias("order_dependent"),
    )


def _instants(steps: pl.DataFrame, sequences: pl.DataFrame) -> pl.DataFrame:
    """The sizes of the instants of each order-dependent case, in time order.

    Every other case has one possible sequence, so its form is one step per instant and is
    not stored.
    """
    dependent = sequences.filter(pl.col("order_dependent")).select("case")
    return (
        steps.join(dependent, on="case", how="semi")
        .group_by("case", "ts")
        .agg(pl.len().alias("size"))
        .sort("case", "ts")
        .group_by("case", maintain_order=True)
        .agg(pl.col("size").alias("instants"))
    )


def _variants(sequences: pl.DataFrame) -> tuple[pl.DataFrame, pl.DataFrame]:
    """The variants, and the variant number of each case with a step.

    Polars groups lists by their encoded content, so two sequences share a group only when
    they are equal. It sorts them element by element, a sequence before any longer one that
    begins with it.
    """
    grouped = (
        sequences.group_by("steps")
        .agg(pl.col("case"), pl.col("order_dependent").sum().alias("order_dependent_cases"))
        .sort("steps")
        .with_row_index("number", offset=1)
    )
    assigned = grouped.select(pl.col("number").alias("variant_number"), "case").explode("case")
    ranked = (
        grouped.with_columns(pl.col("case").list.len().alias("cases"))
        .drop("case")
        .sort(["cases", "number"], descending=[True, False])
        .with_row_index("position", offset=1)
        .with_columns(
            # The first place among equal counts is one more than the variants with more cases.
            pl.col("position").min().over("cases").alias("rank"),
            (pl.len().over("cases") > 1).alias("tied"),
            pl.col("steps").list.len().alias("step_count"),
            pl.col("steps").list.first().alias("first_activity"),
            pl.col("steps").list.last().alias("last_activity"),
        )
        .sort("number")
    )
    return _in_schema(ranked, VARIANT_SCHEMA), assigned
