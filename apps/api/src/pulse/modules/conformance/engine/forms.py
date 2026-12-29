"""The steps of every case, and the distinct forms that they take (ADR-0039, ADR-0045, ADR-0046).

A step is an event that records a completion. A form is a case's instants in time order, each
with its steps as a multiset. Names become numbers in UTF-8 byte order as early as possible, so
comparing numbers compares names. The written order of same-instant events reaches one column
only, ``step_events.event``: which source position stands for which of several equal steps.

Cost: one sort of the steps and one of the distinct forms; everything else is linear.
"""

from collections.abc import Iterable, Sequence
from dataclasses import dataclass

import polars as pl

# The instants in time order, each as its activity names in byte order, repetitions kept.
type Form = tuple[tuple[str, ...], ...]

INPUT_COLUMNS = ("case_id", "activity", "lifecycle", "timestamp", "source_sequence")


@dataclass(frozen=True, eq=False)
class Forms:
    """An event log as forms. No order here comes from the order of the rows handed in."""

    events: int
    steps: int
    other_events: dict[str, int]  # events that are not steps, by lifecycle value
    # number, activity, steps: the names of the steps and the names asked for, in byte order
    activities: pl.DataFrame
    # number, steps, instants, step_count, cases, order_dependent: in form order
    forms: pl.DataFrame
    # case_id, form_number (null without a step), other_events, first_step (the row of the
    # case's first step in ``step_events``, or null): by case ID in byte order
    cases: pl.DataFrame
    # case (its row in ``cases``), activity, event (source position): by case, and in a case
    # in the order of its form's steps, equal steps of one instant in source order
    step_events: pl.DataFrame


def as_form(names: Sequence[str], steps: Sequence[int], instants: Sequence[int]) -> Form:
    """A stored form with names for its numbers. ``names`` are in the order of the numbers."""
    if len(steps) == len(instants):
        return tuple((names[number - 1],) for number in steps)
    form = []
    start = 0
    for size in instants:
        form.append(tuple(names[number - 1] for number in steps[start : start + size]))
        start += size
    return tuple(form)


def forms(events: pl.DataFrame, named: Iterable[str] = ()) -> Forms:
    """The forms of an event log.

    ``events`` has the columns of ``event_logs.service.read_trace_events``: case, activity,
    lifecycle (or null), timestamp and source position. ``named`` are activities that get a
    number although the log may have no step of them: those of the model, which every later
    stage requires.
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
    others = events.filter(~pl.col("is_step")).group_by("lifecycle").agg(pl.len()).sort("lifecycle")
    activities = _activities(events, named)
    observed = (
        events.group_by("case_id")
        .agg((~pl.col("is_step")).sum().alias("other_events"))
        .sort("case_id")
        .with_row_index("case")
    )
    steps = _ordered_steps(events, activities, observed)
    del events

    grouped, assigned = _grouped(steps, activities.height)
    cases = (
        observed.join(assigned, on="case", how="left")
        .sort("case")
        .select(
            "case_id",
            pl.col("form_number").cast(pl.Int32),
            pl.col("other_events").cast(pl.Int32),
            pl.col("first_step").cast(pl.Int64),
        )
    )
    return Forms(
        events=event_count,
        steps=steps.height,
        other_events={str(value): int(count) for value, count in others.iter_rows()},
        activities=activities,
        forms=grouped,
        cases=cases,
        step_events=steps.select("case", "activity", "event"),
    )


def _activities(events: pl.DataFrame, named: Iterable[str]) -> pl.DataFrame:
    """The names of the log's steps and the names asked for, numbered in UTF-8 byte order,
    which is how Polars sorts text."""
    asked = pl.DataFrame({"activity": sorted(set(named))}, schema={"activity": pl.String})
    counted = events.filter(pl.col("is_step")).group_by("activity").agg(pl.len().alias("steps"))
    return (
        asked.join(counted, on="activity", how="full", coalesce=True)
        .sort("activity")
        .with_row_index("number", offset=1)
        .select(
            pl.col("number").cast(pl.Int32),
            "activity",
            pl.col("steps").fill_null(0).cast(pl.Int64),
        )
    )


def _ordered_steps(
    events: pl.DataFrame, activities: pl.DataFrame, observed: pl.DataFrame
) -> pl.DataFrame:
    """The steps as numbers: by case and time, inside an instant by activity, and equal steps
    of one instant by source position.

    ``joins`` marks a step at the instant of the step before it. ADR-0039 writes the form of a
    case whose instants never hold two different activities with one step an instant, so no step
    of such a case is marked.
    """
    ordered = (
        events.filter(pl.col("is_step"))
        .select("case_id", "activity", "ts", "source_sequence")
        .join(activities.select("activity", "number"), on="activity", how="inner")
        .drop("activity")
        .join(observed.select("case_id", "case"), on="case_id", how="inner")
        .drop("case_id")
        .sort("case", "ts", "number", "source_sequence")
    )
    same_instant = (
        (pl.col("case") == pl.col("case").shift(1)) & (pl.col("ts") == pl.col("ts").shift(1))
    ).fill_null(value=False)
    other_activity = pl.col("number") != pl.col("number").shift(1)
    return (
        ordered.with_columns(same_instant.alias("same"))
        .drop("ts")
        .with_columns((pl.col("same") & other_activity).any().over("case").alias("dependent"))
        .select(
            "case",
            pl.col("number").alias("activity"),
            pl.col("source_sequence").cast(pl.Int32).alias("event"),
            (pl.col("same") & pl.col("dependent")).alias("joins"),
        )
    )


def _grouped(steps: pl.DataFrame, activities: int) -> tuple[pl.DataFrame, pl.DataFrame]:
    """The distinct forms in form order, and the form and first step of each case with a step.

    A form becomes one list of numbers, a *token* for each step: the activity's number, plus
    the number of activities when the step joins the instant of the step before it. Comparing
    two such lists is comparing the forms as ADR-0046 orders them. Up to the first difference
    they are equal; there, a list that has ended is a form, or a last instant, that begins the
    other; a step that opens an instant is the smaller token, and it follows an instant that
    begins the other's; and two steps of the same sort compare by name.
    """
    token = pl.col("activity") + activities * pl.col("joins").cast(pl.Int32)
    sequences = (
        steps.select("case", token.alias("token"))
        .with_row_index("first_step")
        .group_by("case", maintain_order=True)
        .agg("token", pl.col("first_step").first())
    )
    # Polars groups lists by their encoded content, so two share a group only when they are
    # equal. It sorts them element by element, a list before any longer one it begins.
    distinct = (
        sequences.group_by("token")
        .agg("case", "first_step")
        .sort("token")
        .with_row_index("number", offset=1)
    )
    assigned = distinct.select(pl.col("number").alias("form_number"), "case", "first_step").explode(
        "case", "first_step"
    )
    joins = pl.col("token") > activities
    tokens = distinct.select("number", "token").explode("token")
    sizes = (
        tokens.group_by("number", (~joins).cum_sum().alias("instant"), maintain_order=True)
        .agg(pl.len().alias("size"))
        .group_by("number", maintain_order=True)
        .agg(pl.col("size").cast(pl.Int32).alias("instants"))
    )
    grouped = (
        tokens.group_by("number", maintain_order=True)
        .agg(
            (pl.col("token") - activities * joins.cast(pl.Int32)).alias("steps"),
            pl.len().alias("step_count"),
            joins.any().alias("order_dependent"),
        )
        .join(sizes, on="number", how="inner")
        .join(distinct.select("number", pl.col("case").list.len().alias("cases")), on="number")
        .sort("number")
        .select(
            pl.col("number").cast(pl.Int32),
            pl.col("steps").cast(pl.List(pl.Int32)),
            "instants",
            pl.col("step_count").cast(pl.Int32),
            pl.col("cases").cast(pl.Int32),
            "order_dependent",
        )
    )
    return grouped, assigned
