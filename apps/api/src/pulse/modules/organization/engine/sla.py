"""The evaluation of an event log under an SLA rule (ADR-0049).

One verdict per case, with the records it rests on. A verdict is the one that every admissible
order of the case's steps gives; it is found by the walk of the record, which tries no order.
The source position decides one thing, which of several events of one instant a verdict names.

The engine receives text: a recorded attribute without a text (a list or an object in the file)
is another value than any that a rule can list.
"""

from collections.abc import Callable
from dataclasses import asdict, dataclass
from typing import Any

import polars as pl

from pulse.modules.organization.engine.canonical import SCHEMA_VERSION, sha256, table_digest
from pulse.modules.organization.engine.events import read_events, total
from pulse.modules.organization.engine.rule import Condition, Rule

SLA_ALGORITHM = "sla"
# Bump on any change that can alter a result: it is part of every result's identity.
SLA_ALGORITHM_VERSION = "1.0.0"
# The names of the rules of ADR-0049, which are part of the identity as well.
SLA_CONFIG = {
    "applies": "attributes_of_the_start",
    "clock": "wall_clock_utc",
    "end": "first_after_start",
    "open": "events_of_the_case",
    "orders": "all_admissible_orders",
    "start": "first",
    "steps": "completed_activities",
}

# The nine outcomes of a case, named as the count columns of ``sla_result``, each with its
# verdict and detail.
OUTCOMES: dict[str, tuple[str, str | None]] = {
    "no_start": ("no_start", None),
    "not_applicable_other_value": ("not_applicable", "other_value"),
    "not_applicable_not_recorded": ("not_applicable", "attribute_not_recorded"),
    "met": ("met", None),
    "breached_end_recorded": ("breached", "end_recorded"),
    "breached_end_not_recorded": ("breached", "end_not_recorded"),
    "open": ("open", None),
    "undetermined_order": ("undetermined", "order"),
    "undetermined_attribute": ("undetermined", "attribute"),
}
# The outcomes of the cases to which the rule applies, and of those to which it does not.
APPLICABLE = (
    "met",
    "breached_end_recorded",
    "breached_end_not_recorded",
    "open",
    "undetermined_order",
)
NOT_APPLICABLE = ("not_applicable_other_value", "not_applicable_not_recorded")

MICROSECONDS = 1_000_000

# The columns of ``sla_case`` in the order in which they are defined, without the result's ID.
SLA_CASE_SCHEMA: dict[str, pl.DataType] = {
    "case_id": pl.String(),
    "verdict": pl.String(),
    "detail": pl.String(),
    "start_record": pl.Int32(),
    "start_us": pl.Int64(),
    "end_record": pl.Int32(),
    "end_us": pl.Int64(),
    "elapsed_us": pl.Int64(),
    "last_record": pl.Int32(),
    "end_at_start_instant": pl.Boolean(),
    "attribute_changed": pl.Boolean(),
}


@dataclass(frozen=True)
class EvaluationTotals:
    """Every count column of ``sla_result``, in the order in which they are defined."""

    events: int
    steps: int
    cases: int
    no_start: int
    not_applicable_other_value: int
    not_applicable_not_recorded: int
    met: int
    breached_end_recorded: int
    breached_end_not_recorded: int
    open: int
    undetermined_order: int
    undetermined_attribute: int
    changed_applicable: int
    changed_not_applicable: int

    # The four groups of ADR-0049 are ``no_start``, ``not_applicable``,
    # ``undetermined_attribute`` and ``applicable``. They add up to the cases.

    @property
    def not_applicable(self) -> int:
        return self.not_applicable_other_value + self.not_applicable_not_recorded

    @property
    def applicable(self) -> int:
        """The denominator of the range. A case of which the log does not record whether the
        rule applies is not in it."""
        return self.met + self.breached + self.open + self.undetermined_order

    @property
    def breached(self) -> int:
        return self.breached_end_recorded + self.breached_end_not_recorded

    @property
    def decided(self) -> int:
        """The denominator of compliance. When it is 0 there is no figure."""
        return self.met + self.breached

    @property
    def met_at_most(self) -> int:
        """The upper end of the range over the applicable cases; the lower is ``met``."""
        return self.met + self.open + self.undetermined_order


@dataclass(frozen=True, eq=False)
class Evaluation:
    """One evaluation. The cases are in byte order of their IDs."""

    rule_checksum: str
    within_seconds: int
    totals: EvaluationTotals
    cases: pl.DataFrame  # SLA_CASE_SCHEMA

    def canonical(self) -> dict[str, Any]:
        """Everything the checksum covers, with the table as a digest (ADR-0050)."""
        return {
            "algorithm": SLA_ALGORITHM,
            "algorithm_version": SLA_ALGORITHM_VERSION,
            "schema_version": SCHEMA_VERSION,
            "config": SLA_CONFIG,
            "rule_checksum": self.rule_checksum,
            **asdict(self.totals),
            "tables": {"sla_case": table_digest(self.cases)},
        }

    def checksum(self) -> str:
        return sha256(self.canonical())


def evaluate(events: pl.DataFrame, rule: Rule, progress: Callable[[], None]) -> Evaluation:
    """The evaluation of an event log under a rule, whatever the order of the log's rows.

    ``events`` has the columns case_id, activity, lifecycle (or null), timestamp and
    source_sequence, and for the condition at index i of ``rule.conditions``, from 0, the
    columns ``value_i`` (its text, or null) and ``recorded_i`` (whether the event records it).
    """
    indexes = range(len(rule.conditions))
    columns = [f"{kind}_{index}" for kind in ("value", "recorded") for index in indexes]
    read = read_events(events, columns, progress)
    del events
    event_count = read.height
    step_count = total(read, pl.col("is_step"))
    latest = pl.col("ts") == pl.col("ts").max()
    observed = (
        read.group_by("case_id")
        .agg(
            pl.col("ts").max().alias("latest_us"),
            pl.col("record").filter(latest).min().alias("latest_record"),
        )
        .sort("case_id")  # Polars sorts text in UTF-8 byte order
        .with_row_index("case")
    )
    read = (
        read.join(observed.select("case_id", "case"), on="case_id", how="inner")
        .with_columns((pl.col("is_step") & (pl.col("activity") == rule.start)).alias("starts"))
        .with_columns((pl.col("is_step") & (pl.col("activity") == rule.end)).alias("ends"))
        .drop("case_id", "activity", "lifecycle", "is_step")
    )
    progress()

    first = pl.col("ts") == pl.col("ts").min().over("case")
    at_start = read.filter(pl.col("starts")).filter(first)
    starts = _starts(at_start, rule.conditions)
    later = read.join(starts.select("case", "start_us"), on="case", how="inner")
    del read
    progress()
    changed = _changed(later, at_start, len(rule.conditions))
    ends = _ends(later)
    del later
    progress()
    cases = (
        observed.join(starts, on="case", how="left")
        .join(ends, on="case", how="left")
        .join(changed, on="case", how="left")
    )
    judged = _judged(cases, rule.within_seconds * MICROSECONDS)
    progress()
    return Evaluation(
        rule_checksum=rule.checksum,
        within_seconds=rule.within_seconds,
        totals=_totals(event_count, step_count, judged),
        cases=judged.select(pl.col(name).cast(dtype) for name, dtype in SLA_CASE_SCHEMA.items()),
    )


def _starts(at_start: pl.DataFrame, conditions: tuple[Condition, ...]) -> pl.DataFrame:
    """Each case's start, and what its steps say of the conditions: whether ``every`` one of
    them meets all, whether ``some`` does, and whether one ``differs``, which is to record
    another value for the attribute of a condition."""
    meets, differs = pl.lit(value=True), pl.lit(value=False)
    for index, condition in enumerate(conditions):
        recorded = pl.col(f"recorded_{index}")
        # A recorded attribute without a text has no value among those of the rule.
        listed = pl.col(f"value_{index}").is_in(list(condition.values)).fill_null(value=False)
        meets = meets & recorded & listed
        differs = differs | (recorded & ~listed)
    return (
        at_start.with_columns(meets.alias("meets"), differs.alias("differs"))
        .group_by("case")
        .agg(
            pl.col("ts").min().alias("start_us"),
            pl.col("record").min().alias("start_record"),
            pl.col("meets").all().alias("every"),
            pl.col("meets").any().alias("some"),
            pl.col("differs").any(),
        )
    )


def _changed(later: pl.DataFrame, at_start: pl.DataFrame, conditions: int) -> pl.DataFrame:
    """The cases with an event after the start's instant, a step or not, that records for the
    attribute of a condition a text that no step of the start records, or no text at all."""
    after = later.filter(pl.col("ts") > pl.col("start_us"))
    found = [pl.DataFrame(schema={"case": later.schema["case"]})]
    for index in range(conditions):
        recorded, value = pl.col(f"recorded_{index}"), pl.col(f"value_{index}").alias("value")
        known = at_start.filter(recorded).select("case", value).drop_nulls().unique()
        # A null equals nothing in a join, so a recorded attribute without a text always stays.
        others = after.filter(recorded).select("case", value)
        found.append(others.join(known, on=["case", "value"], how="anti").select("case"))
    return pl.concat(found).unique().with_columns(pl.lit(value=True).alias("changed"))


def _ends(later: pl.DataFrame) -> pl.DataFrame:
    """The steps of the end activity in each case with a start: whether one shares the start's
    instant, and the first at a later instant."""
    after = pl.col("ts") > pl.col("start_us")
    next_us = pl.col("ts").filter(after).min()
    return (
        later.filter(pl.col("ends"))
        .group_by("case")
        .agg(
            (pl.col("ts") == pl.col("start_us")).any().alias("end_at_start_instant"),
            next_us.alias("next_us"),
            pl.col("record").filter(pl.col("ts") == next_us).min().alias("next_record"),
        )
    )


def _judged(cases: pl.DataFrame, limit_us: int) -> pl.DataFrame:
    """The outcome of every case, and the columns of its row, by case ID.

    The walk of ADR-0049 leaves out a step of the end activity at the start's instant. Such a
    step gives the verdict ``met`` in one order, so the verdict of the walk stands when it is
    ``met`` as well, and is undetermined otherwise.
    """
    shared = pl.col("end_at_start_instant")
    walk = (
        pl.when(pl.col("next_us") - pl.col("start_us") <= limit_us)
        .then(pl.lit("met"))
        .when(pl.col("next_us").is_not_null())
        .then(pl.lit("breached_end_recorded"))
        .when(pl.col("latest_us") - pl.col("start_us") > limit_us)
        .then(pl.lit("breached_end_not_recorded"))
        .otherwise(pl.lit("open"))
    )
    outcome = pl.col("outcome")
    by_later_end = (outcome == "breached_end_recorded") | ((outcome == "met") & ~shared)
    # A case without a start, or undetermined for the attribute, carries no mark.
    marked = pl.col("changed").fill_null(value=False) & outcome.is_in(APPLICABLE + NOT_APPLICABLE)
    verdicts = pl.DataFrame(
        [(name, verdict, detail) for name, (verdict, detail) in OUTCOMES.items()],
        schema={"outcome": pl.String, "verdict": pl.String, "detail": pl.String},
        orient="row",
    )
    return (
        cases.with_columns(shared.fill_null(value=False), walk.alias("walk"))
        .with_columns(
            pl.when(pl.col("start_us").is_null())
            .then(pl.lit("no_start"))
            .when(~pl.col("some") & pl.col("differs"))
            .then(pl.lit("not_applicable_other_value"))
            .when(~pl.col("some"))
            .then(pl.lit("not_applicable_not_recorded"))
            .when(~pl.col("every"))
            .then(pl.lit("undetermined_attribute"))
            .when(shared & (pl.col("walk") != "met"))
            .then(pl.lit("undetermined_order"))
            .otherwise(pl.col("walk"))
            .alias("outcome")
        )
        .with_columns(
            pl.when(by_later_end).then(pl.col("next_record")).alias("end_record"),
            pl.when(by_later_end).then(pl.col("next_us")).alias("end_us"),
            pl.when(outcome == "breached_end_not_recorded")
            .then(pl.col("latest_record"))
            .alias("last_record"),
            marked.alias("attribute_changed"),
        )
        .with_columns((pl.col("end_us") - pl.col("start_us")).alias("elapsed_us"))
        .join(verdicts, on="outcome", how="left")
        .sort("case")
    )


def _totals(events: int, steps: int, judged: pl.DataFrame) -> EvaluationTotals:
    counted = {name: total(judged, pl.col("outcome") == name) for name in OUTCOMES}
    changed = judged.filter(pl.col("attribute_changed"))
    return EvaluationTotals(
        events=events,
        steps=steps,
        cases=judged.height,
        **counted,
        changed_applicable=total(changed, pl.col("outcome").is_in(APPLICABLE)),
        changed_not_applicable=total(changed, pl.col("outcome").is_in(NOT_APPLICABLE)),
    )
