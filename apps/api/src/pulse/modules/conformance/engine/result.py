"""A conformance result: every form checked and aligned within the budgets, and its tables.

``conformance`` runs four stages, which a caller that times them can also run one by one:
``forms`` (in its own file), ``check_forms``, ``align_forms`` and ``assemble``. The first one
needs the names of the model, ``forms(events, model.machine().activities)``; the others refuse
forms that were made without them. The budgets are spent in budget order, exactly as the two
tables of ADR-0046 say, so an outcome at a limit depends on the forms and the model only.
"""

import hashlib
from collections.abc import Callable, Iterator
from dataclasses import asdict, dataclass
from typing import Any

import polars as pl

from pulse.modules.conformance.engine.alignment import (
    EXTRA,
    MISSING,
    SYNCHRONOUS,
    Aligner,
    points,
    steps_read,
)
from pulse.modules.conformance.engine.canonical import (
    ALGORITHM,
    ALGORITHM_VERSION,
    SCHEMA_VERSION,
    canonical_json,
    table_digest,
)
from pulse.modules.conformance.engine.forms import Form, Forms, as_form, forms
from pulse.modules.conformance.engine.model import Model
from pulse.modules.conformance.engine.verdicts import (
    CONFORMING,
    DEVIATING,
    LIMIT,
    ORDER,
    UNDETERMINED,
    Check,
    check,
)

# The two scopes of a budget: its value for one form, and its value for the result.
FORM_SCOPE, RESULT_SCOPE = "form", "result"

KIND_NAMES = {EXTRA: "extra", MISSING: "missing"}

# The result tables: the columns of ``conformance_activity``, ``conformance_form``,
# ``conformance_case`` and ``conformance_deviation`` in the order in which those are defined,
# without the result's ID.
ACTIVITY_SCHEMA: dict[str, pl.DataType] = {
    "number": pl.Int32(),
    "activity": pl.String(),
    "in_model": pl.Boolean(),
    "steps": pl.Int64(),
    "extra": pl.Int64(),
    "missing": pl.Int64(),
    "extra_cases": pl.Int32(),
    "missing_cases": pl.Int32(),
}
FORM_SCHEMA: dict[str, pl.DataType] = {
    "number": pl.Int32(),
    "steps": pl.List(pl.Int32()),
    "instants": pl.List(pl.Int32()),
    "step_count": pl.Int32(),
    "cases": pl.Int32(),
    "order_dependent": pl.Boolean(),
    "verdict": pl.String(),
    "reason": pl.String(),
    "limit_scope": pl.String(),
    "may_be_incomplete": pl.Boolean(),
    "pairs": pl.Int64(),
    "cost": pl.Int32(),
    "move_kinds": pl.List(pl.Int16()),
    "move_activities": pl.List(pl.Int32()),
    "not_listed": pl.String(),
}
CASE_SCHEMA: dict[str, pl.DataType] = {
    "case_id": pl.String(),
    "form_number": pl.Int32(),
    "verdict": pl.String(),
    "reason": pl.String(),
    "limit_scope": pl.String(),
    "may_be_incomplete": pl.Boolean(),
    "other_events": pl.Int32(),
}
DEVIATION_SCHEMA: dict[str, pl.DataType] = {
    "case_id": pl.String(),
    "place": pl.Int32(),
    "kind": pl.String(),
    "activity_number": pl.Int32(),
    "event": pl.Int32(),
    "before_event": pl.Int32(),
    "after_event": pl.Int32(),
}


@dataclass(frozen=True)
class Budgets:
    """The four budgets of ADR-0046: reachable pairs for the checks, sizes for the alignments."""

    check_per_form: int
    check_per_result: int
    alignment_per_form: int
    alignment_per_result: int

    def config(self) -> dict[str, Any]:
        """The normalised configuration, which is part of a result's identity."""
        return {
            "alignment": {
                "cost": "unit",
                "order": "synchronous_extra_missing_then_bytes",
                "per_form": self.alignment_per_form,
                "per_result": self.alignment_per_result,
            },
            "check": {"per_form": self.check_per_form, "per_result": self.check_per_result},
            "orders": "all_admissible_orders",
            "steps": "completed_activities",
        }


@dataclass(frozen=True)
class Totals:
    """Every count column of ``conformance_result``, in the order in which they are defined."""

    events: int
    steps: int
    other_events: dict[str, int]  # events that are not steps, by lifecycle value
    cases: int
    cases_without_steps: int
    cases_with_other_events: int
    activities: int
    activities_not_in_model: int
    activities_not_in_log: int
    forms: int
    model_states: int
    shortest_run: int
    conforming: int
    deviating: int
    deviating_may_be_incomplete: int
    undetermined_order: int
    undetermined_limit_form: int
    undetermined_limit_result: int
    forms_conforming: int
    forms_deviating: int
    forms_deviating_may_be_incomplete: int
    forms_undetermined_order: int
    forms_undetermined_limit_form: int
    forms_undetermined_limit_result: int
    check_pairs_used: int
    not_listed_form: int
    not_listed_result: int
    forms_not_listed_form: int
    forms_not_listed_result: int
    alignment_size_used: int
    aligned_cases: int
    alignment_cost: int
    alignment_worst: int

    @property
    def case_fitness(self) -> tuple[int, int] | None:
        """Conforming and decided cases. ``None``, and no figure, when no case is decided."""
        decided = self.conforming + self.deviating
        return (self.conforming, decided) if decided else None

    @property
    def alignment_fitness(self) -> tuple[int, int, int] | None:
        """The cost, the worst cost and the cases they are summed over: the figure is one less
        cost by worst. ``None``, and no figure, when there is no such case."""
        if not self.aligned_cases:
            return None
        return self.alignment_cost, self.alignment_worst, self.aligned_cases


@dataclass(frozen=True, eq=False)
class Result:
    """One result. Every table is in primary-key order."""

    model_checksum: str
    budgets: Budgets
    totals: Totals
    activities: pl.DataFrame  # ACTIVITY_SCHEMA
    forms: pl.DataFrame  # FORM_SCHEMA
    cases: pl.DataFrame  # CASE_SCHEMA
    deviations: pl.DataFrame  # DEVIATION_SCHEMA
    # Not stored and not in the checksum: the steps of the log (``Forms.step_events``), against
    # which the invariants hold the events that the deviations name.
    step_events: pl.DataFrame

    def canonical(self) -> dict[str, Any]:
        """Everything the checksum covers, with the tables as digests (ADR-0046)."""
        return {
            "algorithm": ALGORITHM,
            "algorithm_version": ALGORITHM_VERSION,
            "schema_version": SCHEMA_VERSION,
            "config": self.budgets.config(),
            "model_checksum": self.model_checksum,
            **asdict(self.totals),
            "tables": {
                "conformance_activity": table_digest(self.activities),
                "conformance_form": table_digest(self.forms),
                "conformance_case": table_digest(self.cases),
                "conformance_deviation": table_digest(self.deviations),
            },
        }

    def checksum(self) -> str:
        return hashlib.sha256(canonical_json(self.canonical())).hexdigest()


@dataclass(frozen=True, eq=False)
class Checks:
    """The verdict of every form, and what the checks took from the result's budget."""

    # number, verdict, reason, limit_scope, may_be_incomplete, pairs
    outcomes: pl.DataFrame
    pairs_used: int


class TooManyDeviationsError(Exception):
    """The result would have more deviation rows than the limit of a check (ADR-0046, amendment
    of 2026-12-25). It carries two numbers and nothing of the log or the model.

    ``rows`` is the sum up to and including the form that passed the limit. It is the same for
    the same input, because the forms come in budget order, but it is not the total of the
    result: the forms after that one were never aligned.
    """

    def __init__(self, rows: int, limit: int) -> None:
        super().__init__(f"at least {rows} deviation rows, and the limit is {limit}")
        self.rows = rows
        self.limit = limit


@dataclass(frozen=True, eq=False)
class Alignments:
    """The alignment of every deviating form, or the scope that left it out."""

    # number, cost, move_kinds, move_activities, not_listed
    outcomes: pl.DataFrame
    # form_number, place, kind, activity_number, and the steps (places in the form from 0) that
    # the move reads, and that the nearest moves before and after a missing one read
    deviations: pl.DataFrame
    size_used: int


def conformance(
    events: pl.DataFrame,
    model: Model,
    budgets: Budgets,
    progress: Callable[[], None],
    *,
    max_deviation_rows: int | None = None,
) -> Result:
    """The result of checking an event log, whatever the order of its rows, against a model.

    ``events`` has the columns of ``event_logs.service.read_trace_events``. ``progress`` is
    called between forms, and inside one check or one search at least once every 100,000 pairs
    or nodes. ``max_deviation_rows`` is the limit of ``align_forms``.
    """
    found = forms(events, model.machine().activities)
    del events
    progress()
    checks = check_forms(found, model, budgets, progress)
    alignments = align_forms(
        found, checks, model, budgets, progress, max_deviation_rows=max_deviation_rows
    )
    return assemble(found, checks, alignments, model, budgets)


def _refuse_unnumbered(found: Forms, model: Model) -> None:
    """Every activity of the model needs a number: a missing move may name any of them, and each
    has its row in the result. The message holds no name."""
    if not set(model.machine().activities).issubset(found.activities.get_column("activity")):
        raise ValueError("the forms were made without the activities of the model")


# --- the checks of the orders ----------------------------------------------------------------


def check_forms(
    found: Forms, model: Model, budgets: Budgets, progress: Callable[[], None]
) -> Checks:
    """The verdict of every form: at once with one admissible order, else within the budget."""
    _refuse_unnumbered(found, model)
    machine = model.machine()
    left = budgets.check_per_result
    stopped = False
    rows: list[tuple[int, str, str | None, str | None, bool | None, int | None]] = []
    for number, form, several in _in_budget_order(found, found.forms):
        scope = None
        if several and stopped:
            outcome, scope = Check(UNDETERMINED, LIMIT), RESULT_SCOPE
        else:
            allowed = min(budgets.check_per_form, left)
            outcome = check(machine, form, allowed, progress)
            if outcome.reason == LIMIT:
                if budgets.check_per_form <= left:
                    scope = FORM_SCOPE
                    left -= budgets.check_per_form
                else:
                    scope = RESULT_SCOPE
                    stopped = True
            elif outcome.pairs is not None:
                left -= outcome.pairs
        rows.append(
            (
                number,
                outcome.verdict,
                outcome.reason,
                scope,
                outcome.may_be_incomplete,
                outcome.pairs,
            )
        )
        progress()
    names = ("number", "verdict", "reason", "limit_scope", "may_be_incomplete", "pairs")
    outcomes = pl.DataFrame(rows, schema={name: FORM_SCHEMA[name] for name in names}, orient="row")
    return Checks(outcomes, budgets.check_per_result - left)


def _in_budget_order(found: Forms, chosen: pl.DataFrame) -> Iterator[tuple[int, Form, bool]]:
    """Forms by their cases, most first, then in form order (ADR-0046): the number, the form,
    and whether it has several admissible orders."""
    names = found.activities.get_column("activity").to_list()
    ordered = chosen.sort(["cases", "number"], descending=[True, False])
    rows = ordered.select("number", "steps", "instants", "order_dependent").iter_rows()
    for number, steps, instants, several in rows:
        yield number, as_form(names, steps, instants), several


# --- the alignments --------------------------------------------------------------------------

_DEVIATION_COLUMNS: dict[str, pl.DataType] = {
    "form_number": pl.Int32(),
    "place": pl.Int32(),
    "kind": pl.String(),
    "activity_number": pl.Int32(),
    "step": pl.Int64(),
    "before": pl.Int64(),
    "after": pl.Int64(),
}


def align_forms(
    found: Forms,
    checks: Checks,
    model: Model,
    budgets: Budgets,
    progress: Callable[[], None],
    *,
    max_deviation_rows: int | None = None,
) -> Alignments:
    """The canonical alignment of every deviating form that the budget lists.

    With ``max_deviation_rows``, the rows of the deviation table are counted before any of them
    is built: each form adds its extra and missing moves times its cases, and the first form that
    takes the sum above the limit ends the work with ``TooManyDeviationsError``. The limit is no
    budget: it changes nothing in a result within it. ``None`` is no limit.
    """
    _refuse_unnumbered(found, model)
    deviating = found.forms.join(
        checks.outcomes.filter(pl.col("verdict") == DEVIATING).select("number"),
        on="number",
        how="semi",
    )
    numbers = {name: number for number, name, _ in found.activities.iter_rows()}
    cases_of = dict(deviating.select("number", "cases").iter_rows())
    aligner: Aligner | None = None
    left = budgets.alignment_per_result
    rows = 0  # of the deviation table; a Python integer, so it cannot overflow
    outcomes: list[tuple[int, int | None, list[int] | None, list[int] | None, str | None]] = []
    deviations: list[_Deviation] = []
    for number, form, _ in _in_budget_order(found, deviating):
        size = model.states * points(form, budgets.alignment_per_form // model.states)
        if size > budgets.alignment_per_form:
            outcomes.append((number, None, None, None, FORM_SCOPE))
        elif size > left:
            outcomes.append((number, None, None, None, RESULT_SCOPE))
        else:
            left -= size
            aligner = aligner or Aligner(model.machine(), progress)
            found_alignment = aligner.align(form)
            kinds = [kind for kind, _ in found_alignment.moves]
            rows += sum(kind != SYNCHRONOUS for kind in kinds) * cases_of[number]
            if max_deviation_rows is not None and rows > max_deviation_rows:
                raise TooManyDeviationsError(rows, max_deviation_rows)
            activities = [numbers[activity] for _, activity in found_alignment.moves]
            outcomes.append((number, found_alignment.cost, kinds, activities, None))
            read = steps_read(form, found_alignment.moves)
            deviations.extend(_deviations(number, kinds, activities, read))
        progress()
    names = ("number", "cost", "move_kinds", "move_activities", "not_listed")
    return Alignments(
        pl.DataFrame(outcomes, schema={name: FORM_SCHEMA[name] for name in names}, orient="row"),
        pl.DataFrame(deviations, schema=_DEVIATION_COLUMNS, orient="row"),
        budgets.alignment_per_result - left,
    )


type _Deviation = tuple[int, int, str, int, int | None, int | None, int | None]


def _deviations(
    form_number: int, kinds: list[int], activities: list[int], read: list[int | None]
) -> list[_Deviation]:
    """The extra and missing moves of one alignment, each at its place among all moves."""
    after: list[int | None] = [None] * len(read)
    following = None
    for at in reversed(range(len(read))):
        after[at] = following
        if read[at] is not None:
            following = read[at]
    found: list[_Deviation] = []
    before = None
    for at, (kind, activity, step) in enumerate(zip(kinds, activities, read, strict=True)):
        place = at + 1
        if kind == EXTRA:
            found.append((form_number, place, KIND_NAMES[kind], activity, step, None, None))
        elif kind != SYNCHRONOUS:
            found.append((form_number, place, KIND_NAMES[kind], activity, None, before, after[at]))
        if step is not None:
            before = step
    return found


# --- the tables and the totals ---------------------------------------------------------------


def assemble(
    found: Forms, checks: Checks, alignments: Alignments, model: Model, budgets: Budgets
) -> Result:
    """The rows of every table, and the totals counted from them."""
    _refuse_unnumbered(found, model)
    form_rows = _in_schema(
        found.forms.join(checks.outcomes, on="number", how="left")
        .join(alignments.outcomes, on="number", how="left")
        .sort("number"),
        FORM_SCHEMA,
    )
    copied = ("verdict", "reason", "limit_scope", "may_be_incomplete")
    case_rows = _in_schema(
        found.cases.with_row_index("case")
        .join(
            form_rows.select(pl.col("number").alias("form_number"), *copied),
            on="form_number",
            how="left",
        )
        .sort("case"),
        CASE_SCHEMA,
    )
    activities = _activity_rows(found, alignments, frozenset(model.machine().activities))
    return Result(
        model_checksum=model.checksum,
        budgets=budgets,
        totals=_totals(found, checks, alignments, model, activities, form_rows),
        activities=activities,
        forms=form_rows,
        cases=case_rows,
        deviations=_deviation_rows(found, alignments),
        step_events=found.step_events,
    )


def _in_schema(frame: pl.DataFrame, schema: dict[str, pl.DataType]) -> pl.DataFrame:
    """Exactly the columns of a result table. A number that does not fit its type raises."""
    return frame.select(pl.col(name).cast(dtype) for name, dtype in schema.items())


def _deviation_rows(found: Forms, alignments: Alignments) -> pl.DataFrame:
    """One row for each deviation of a form and each of its cases, with the events it names."""
    rows = (
        found.cases.with_row_index("case")
        .select("case", "case_id", "form_number", "first_step")
        .join(alignments.deviations, on="form_number", how="inner")
        .sort("case", "place")
    )
    events = found.step_events.get_column("event")

    def named(step: str) -> pl.Series:
        # A step of the form is the case's first row of steps and as many rows on.
        row = rows.get_column("first_step") + rows.get_column(step)
        return pl.select(
            pl.when(row.is_not_null()).then(events.gather(row.fill_null(0)))
        ).to_series()

    return _in_schema(
        rows.with_columns(
            named("step").alias("event"),
            named("before").alias("before_event"),
            named("after").alias("after_event"),
        ),
        DEVIATION_SCHEMA,
    )


def _activity_rows(found: Forms, alignments: Alignments, in_model: frozenset[str]) -> pl.DataFrame:
    """Every activity with the deviations that name it, counted over the cases of the forms."""
    counted = found.activities.select("number", "activity", "steps").with_columns(
        pl.Series(
            "in_model",
            [name in in_model for name in found.activities.get_column("activity")],
            dtype=pl.Boolean,
        )
    )
    # For each form and activity: how often each kind names it, in every case of the form.
    per_form = (
        alignments.deviations.group_by("form_number", "kind", "activity_number")
        .agg(pl.len().cast(pl.Int64).alias("times"))
        .join(
            found.forms.select(
                pl.col("number").alias("form_number"), pl.col("cases").cast(pl.Int64)
            ),
            on="form_number",
            how="inner",
        )
    )
    for kind in KIND_NAMES.values():
        counted = counted.join(
            per_form.filter(pl.col("kind") == kind)
            .group_by(pl.col("activity_number").alias("number"))
            .agg(
                (pl.col("times") * pl.col("cases")).sum().alias(kind),
                pl.col("cases").sum().alias(f"{kind}_cases"),
            ),
            on="number",
            how="left",
        ).with_columns(pl.col(kind, f"{kind}_cases").fill_null(0))
    return _in_schema(counted.sort("number"), ACTIVITY_SCHEMA)


def _totals(
    found: Forms,
    checks: Checks,
    alignments: Alignments,
    model: Model,
    activities: pl.DataFrame,
    form_rows: pl.DataFrame,
) -> Totals:
    def counted(**values: str | bool) -> tuple[int, int]:
        """The cases and the forms with these values."""
        matching = form_rows.filter(*(pl.col(name) == value for name, value in values.items()))
        return _total(matching, pl.col("cases")), matching.height

    conforming = counted(verdict=CONFORMING)
    deviating = counted(verdict=DEVIATING)
    may_be_incomplete = counted(verdict=DEVIATING, may_be_incomplete=True)
    order = counted(reason=ORDER)
    limit_form = counted(reason=LIMIT, limit_scope=FORM_SCOPE)
    limit_result = counted(reason=LIMIT, limit_scope=RESULT_SCOPE)
    not_listed_form = counted(not_listed=FORM_SCOPE)
    not_listed_result = counted(not_listed=RESULT_SCOPE)
    # The population of alignment fitness: a conforming case costs 0.
    aligned = form_rows.filter((pl.col("verdict") == CONFORMING) | pl.col("cost").is_not_null())
    cases = pl.col("cases").cast(pl.Int64)
    return Totals(
        events=found.events,
        steps=found.steps,
        other_events=found.other_events,
        cases=found.cases.height,
        cases_without_steps=found.cases.get_column("form_number").null_count(),
        cases_with_other_events=found.cases.filter(pl.col("other_events") > 0).height,
        activities=activities.height,
        activities_not_in_model=activities.filter(~pl.col("in_model")).height,
        activities_not_in_log=activities.filter(pl.col("steps") == 0).height,
        forms=form_rows.height,
        model_states=model.states,
        shortest_run=model.shortest_run,
        conforming=conforming[0],
        deviating=deviating[0],
        deviating_may_be_incomplete=may_be_incomplete[0],
        undetermined_order=order[0],
        undetermined_limit_form=limit_form[0],
        undetermined_limit_result=limit_result[0],
        forms_conforming=conforming[1],
        forms_deviating=deviating[1],
        forms_deviating_may_be_incomplete=may_be_incomplete[1],
        forms_undetermined_order=order[1],
        forms_undetermined_limit_form=limit_form[1],
        forms_undetermined_limit_result=limit_result[1],
        check_pairs_used=checks.pairs_used,
        not_listed_form=not_listed_form[0],
        not_listed_result=not_listed_result[0],
        forms_not_listed_form=not_listed_form[1],
        forms_not_listed_result=not_listed_result[1],
        alignment_size_used=alignments.size_used,
        aligned_cases=_total(aligned, cases),
        alignment_cost=_total(aligned, cases * pl.col("cost").fill_null(0)),
        alignment_worst=_total(aligned, cases * (pl.col("step_count") + model.shortest_run)),
    )


def _total(frame: pl.DataFrame, value: pl.Expr) -> int:
    """A sum in 64 bits; 0 for an empty frame."""
    return int(frame.select(value.cast(pl.Int64).sum()).item() or 0)
