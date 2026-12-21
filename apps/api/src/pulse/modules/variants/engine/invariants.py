"""What every grouping has to satisfy before it is stored (ADR-0040).

Each check recomputes something the definitions guarantee, where possible in another way than
the engine did. A line in the answer means a bug, or events that are not the dataset's: the
job fails and stores nothing. The lines hold counts only, never a name or a case ID.

The checks receive the result and two counts of the dataset, not its events. So they cannot
detect these, which the tests of the engine have to rule out:

- a case assigned to a wrong variant when every count still agrees: a variant of the same length
  with the same activities in another order, or two cases exchanged between any two variants;
- a wrong start or end time, unless the case would end before it starts.
"""

from itertools import pairwise

import polars as pl

from pulse.modules.variants.engine.grouping import Grouping

_CHUNK = 50_000


def violations(grouping: Grouping, events: int, cases: int) -> list[str]:
    """Every broken invariant. ``events`` and ``cases`` are the dataset's own counts."""
    checks = [
        *_accounting(grouping, events, cases),
        *_activity_checks(grouping),
        *_variant_checks(grouping),
        *_ranking_checks(grouping),
        *_case_checks(grouping),
        *_assignment_checks(grouping),
    ]
    return [problem for holds, problem in checks if not holds]


Check = tuple[bool, str]


def _total(frame: pl.DataFrame, value: pl.Expr) -> int:
    """A sum in 64 bits; 0 for an empty frame."""
    return int(frame.select(value.cast(pl.Int64).sum()).item() or 0)


def _failing(frame: pl.DataFrame, holds: pl.Expr) -> int:
    """The rows for which a condition is false or cannot be decided."""
    return frame.filter(~holds.fill_null(value=False)).height


def _numbered(frame: pl.DataFrame, column: str) -> bool:
    """The column is 1, 2, 3 and so on, in the order of the frame."""
    return _failing(frame, pl.col(column) == pl.int_range(1, pl.len() + 1)) == 0


def _accounting(grouping: Grouping, events: int, cases: int) -> list[Check]:
    totals, variants, case_rows = grouping.totals, grouping.variants, grouping.cases
    other = sum(totals.other_events.values())
    grouped = _total(variants, pl.col("cases"))
    sequenced = _total(variants, pl.col("cases").cast(pl.Int64) * pl.col("steps").list.len())
    without = case_rows.get_column("variant_number").null_count()
    other_by_case = _total(case_rows, pl.col("other_events"))
    dependent = _total(variants, pl.col("order_dependent_cases"))
    with_other = case_rows.filter(pl.col("other_events") > 0).height
    return [
        (totals.events == events, f"{totals.events} events grouped, the dataset has {events}"),
        (totals.cases == cases, f"{totals.cases} cases grouped, the dataset has {cases}"),
        (
            totals.steps + other == totals.events,
            f"{totals.steps} steps and {other} other events are not {totals.events} events",
        ),
        (
            sequenced == totals.steps,
            f"{sequenced} steps in the cases of all variants, {totals.steps} in total",
        ),
        (
            other_by_case == other,
            f"{other_by_case} other events over the cases, {other} by lifecycle value",
        ),
        (
            "complete" not in totals.other_events and 0 not in totals.other_events.values(),
            "the other events by lifecycle value hold a completion or an empty count",
        ),
        (
            grouped + without == totals.cases,
            f"{grouped} cases in variants and {without} without a step are not {totals.cases}",
        ),
        (
            grouped == totals.cases_with_steps,
            f"{grouped} cases in variants, {totals.cases_with_steps} with a step in total",
        ),
        (
            with_other == totals.cases_with_other_events,
            f"{with_other} cases with other events, {totals.cases_with_other_events} in total",
        ),
        (
            dependent == totals.order_dependent_cases,
            f"{dependent} order-dependent cases over the variants, "
            f"{totals.order_dependent_cases} in total",
        ),
        (
            case_rows.height == totals.cases,
            f"{case_rows.height} case rows, {totals.cases} cases in total",
        ),
        (
            variants.height == totals.variants,
            f"{variants.height} variant rows, {totals.variants} variants in total",
        ),
        (
            grouping.activities.height == totals.activities,
            f"{grouping.activities.height} activity rows, {totals.activities} in total",
        ),
    ]


def _activity_checks(grouping: Grouping) -> list[Check]:
    activities = grouping.activities
    names = [name.encode() for name in activities.get_column("activity").to_list()]
    # Each activity's steps, counted again from the sequences and the cases that share them.
    counted = (
        grouping.variants.select(
            pl.col("steps").alias("number"), pl.col("cases").cast(pl.Int64).alias("counted")
        )
        .explode("number")
        .group_by("number")
        .agg(pl.col("counted").sum())
    )
    compared = activities.select("number", "steps").join(
        counted, on="number", how="full", coalesce=True
    )
    differing = _failing(compared, pl.col("steps").fill_null(0) == pl.col("counted").fill_null(0))
    other = _total(activities, pl.col("other_events"))
    unused = _failing(activities, pl.col("steps") + pl.col("other_events") > 0)
    return [
        (_numbered(activities, "number"), "activity numbers are not complete and in order"),
        (
            all(before < after for before, after in pairwise(names)),
            "activity names are not unique and in byte order",
        ),
        (differing == 0, f"{differing} activities whose steps differ from the sequences"),
        (
            other == sum(grouping.totals.other_events.values()),
            f"{other} other events over the activities differ from those by lifecycle value",
        ),
        (unused == 0, f"{unused} activities without an event"),
    ]


def _variant_checks(grouping: Grouping) -> list[Check]:
    variants = grouping.variants
    steps = pl.col("steps").list
    ends = _failing(
        variants,
        (pl.col("step_count") == steps.len())
        & (pl.col("first_activity") == steps.first())
        & (pl.col("last_activity") == steps.last()),
    )
    counts = _failing(
        variants,
        (pl.col("cases") >= 1) & pl.col("order_dependent_cases").is_between(0, pl.col("cases")),
    )
    return [
        (_numbered(variants, "number"), "variant numbers are not complete and in order"),
        (
            _strictly_ascending(variants.get_column("steps")),
            "sequences are not unique, not empty and in their order",
        ),
        (ends == 0, f"{ends} variants whose length, first or last step is not their sequence's"),
        (counts == 0, f"{counts} variants without a case, or with too many order-dependent ones"),
    ]


def _strictly_ascending(sequences: pl.Series) -> bool:
    """Each sequence is after the one before it, compared by Python and not by Polars."""
    previous: list[int] = []  # before every sequence but the empty one
    for start in range(0, sequences.len(), _CHUNK):
        for steps in sequences.slice(start, _CHUNK).to_list():
            if not previous < (steps or []):
                return False
            previous = steps
    return True


def _ranking_checks(grouping: Grouping) -> list[Check]:
    ordered = grouping.variants.sort("position")
    cases, number = pl.col("cases"), pl.col("number")
    misplaced = _failing(
        ordered.with_columns(
            cases.shift(1).alias("cases_before"), number.shift(1).alias("number_before")
        ).slice(1),
        (cases < pl.col("cases_before"))
        | ((cases == pl.col("cases_before")) & (number > pl.col("number_before"))),
    )
    ranks = _failing(ordered, pl.col("rank") == cases.rank("min", descending=True))
    ties = _failing(ordered, pl.col("tied") == (pl.len().over("cases") > 1))
    return [
        (_numbered(ordered, "position"), "positions are not complete and unique"),
        (misplaced == 0, f"{misplaced} variants out of the order of the ranking"),
        (ranks == 0, f"{ranks} ranks do not follow from the counts"),
        (ties == 0, f"{ties} variants wrongly marked as tied or not tied"),
    ]


def _case_checks(grouping: Grouping) -> list[Check]:
    cases = grouping.cases
    case_id = pl.col("case_id")
    repeated = _failing(
        cases.select(case_id, case_id.shift(1).alias("before")).slice(1), case_id > pl.col("before")
    )
    values = _failing(
        cases, (pl.col("started_us") <= pl.col("ended_us")) & (pl.col("other_events") >= 0)
    )
    empty = cases.filter(pl.col("variant_number").is_null())
    unexplained = _failing(empty, pl.col("other_events") > 0)
    # Cases of one variant with the same instants have one form: it is checked once for all.
    forms = (
        cases.filter(pl.col("instants").is_not_null())
        .group_by("variant_number", "instants")
        .agg(pl.len().alias("sharing"))
        .join(
            grouping.variants.select(pl.col("number").alias("variant_number"), "steps"),
            on="variant_number",
            how="left",
        )
        .select("steps", "instants", "sharing")
    )
    instants = sum(
        sharing for steps, sizes, sharing in forms.iter_rows() if not _order_decides(steps, sizes)
    )
    return [
        (repeated == 0, f"{repeated} cases repeated or out of byte order"),
        (values == 0, f"{values} cases that end before they start, or with a negative count"),
        (unexplained == 0, f"{unexplained} cases without any event"),
        (
            instants == 0,
            f"{instants} cases whose instants do not make up their sequence, "
            "or never hold two different activities",
        ),
    ]


def _order_decides(steps: list[int] | None, sizes: list[int]) -> bool:
    """The sizes cut the whole sequence into instants, and one of them holds two different
    activities. ``steps`` is null for a case without a variant."""
    if steps is None or sum(sizes) != len(steps) or min(sizes, default=0) < 1:
        return False
    start = 0
    for size in sizes:
        if len(set(steps[start : start + size])) > 1:
            return True
        start += size
    return False


def _assignment_checks(grouping: Grouping) -> list[Check]:
    """The cases of each variant, counted from the case rows."""
    counted = (
        grouping.cases.filter(pl.col("variant_number").is_not_null())
        .group_by(pl.col("variant_number").alias("number"))
        .agg(
            pl.len().alias("rows"),
            pl.col("instants").is_not_null().sum().alias("dependent_rows"),
        )
    )
    compared = grouping.variants.select("number", "cases", "order_dependent_cases").join(
        counted, on="number", how="full", coalesce=True
    )
    # A variant without a row, and a row without a variant, are null on one side: both fail.
    cases = _failing(compared, pl.col("cases") == pl.col("rows"))
    dependent = _failing(compared, pl.col("order_dependent_cases") == pl.col("dependent_rows"))
    return [
        (cases == 0, f"{cases} variants whose cases differ from the case rows"),
        (
            dependent == 0,
            f"{dependent} variants whose order-dependent cases differ from the case rows",
        ),
    ]
