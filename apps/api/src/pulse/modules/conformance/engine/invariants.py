"""What every conformance result has to satisfy before it is stored (ADR-0046).

Each check recomputes something that the definitions guarantee, where possible in another way
than the engine did. A line in the answer means a bug, or events that are not the dataset's: the
job fails and stores nothing. The lines hold counts only, never a name or a case ID.

Each case's steps are held against the form that its row names, so a case with another case's
form is found also when every count agrees. What stays unseen about a form is a wrong boundary
between its instants, and a wrong verdict or alignment for the right form: an alignment is
confirmed to be valid and to have its cost, not to be the shortest or the canonical one, and the
walk behind a verdict is not repeated. Nor is the log read again: its steps, and how many other
events each case has, are taken as the engine read them, and only their totals are held against
the dataset. The hand-calculated fixtures and the independent reference are for all of that.
"""

from collections import Counter
from collections.abc import Iterator
from dataclasses import dataclass, field
from itertools import pairwise
from typing import Any

import polars as pl

from pulse.modules.conformance.engine.alignment import EXTRA, MISSING, SYNCHRONOUS, points
from pulse.modules.conformance.engine.forms import as_form
from pulse.modules.conformance.engine.model import Machine, Model
from pulse.modules.conformance.engine.result import (
    FORM_SCOPE,
    KIND_NAMES,
    RESULT_SCOPE,
    Result,
)
from pulse.modules.conformance.engine.verdicts import (
    CONFORMING,
    DEVIATING,
    LIMIT,
    ORDER,
    UNDETERMINED,
)

Check = tuple[bool, str]
Row = dict[str, Any]


def violations(
    result: Result, model: Model, *, events: int | None = None, cases: int | None = None
) -> list[str]:
    """Every broken invariant. ``events`` and ``cases`` are the dataset's own counts: with them
    the result is also held against the dataset, and not only against itself."""
    named = _named_steps(result, model)
    checks = [
        *_dataset(result, events, cases),
        *_accounting(result),
        *_model_checks(result, model),
        *_activity_checks(result, model),
        *_form_checks(result, model, named),
        *_budget_checks(result, model),
        *_case_checks(result),
        *_deviation_checks(result, named),
        *_total_checks(result),
    ]
    return [problem for holds, problem in checks if not holds]


# --- small helpers ---------------------------------------------------------------------------


def _total(frame: pl.DataFrame, value: pl.Expr) -> int:
    """A sum in 64 bits; 0 for an empty frame."""
    return int(frame.select(value.cast(pl.Int64).sum()).item() or 0)


def _failing(frame: pl.DataFrame, holds: pl.Expr) -> int:
    """The rows for which a condition is false or cannot be decided."""
    return frame.filter(~holds.fill_null(value=False)).height


def _numbered(frame: pl.DataFrame) -> bool:
    """The numbers are 1, 2, 3 and so on, in the order of the frame."""
    return _failing(frame, pl.col("number") == pl.int_range(1, pl.len() + 1)) == 0


def _equal(stated: int, counted: int, what: str) -> Check:
    return stated == counted, f"{what}: {stated} stated, {counted} counted"


# --- the log and the model -------------------------------------------------------------------


def _dataset(result: Result, events: int | None, cases: int | None) -> Iterator[Check]:
    if events is not None:
        yield _equal(result.totals.events, events, "events of the dataset")
    if cases is not None:
        yield _equal(result.totals.cases, cases, "cases of the dataset")


def _accounting(result: Result) -> list[Check]:
    totals, form_rows, case_rows = result.totals, result.forms, result.cases
    other = sum(totals.other_events.values())
    form_cases = _total(form_rows, pl.col("cases"))
    without = case_rows.get_column("form_number").null_count()
    in_forms = _total(form_rows, pl.col("cases").cast(pl.Int64) * pl.col("step_count"))
    silent = case_rows.filter(pl.col("form_number").is_null() & (pl.col("other_events") < 1))
    return [
        _equal(totals.cases, case_rows.height, "cases"),
        _equal(totals.cases, form_cases + without, "cases of all forms and without a step"),
        _equal(totals.cases_without_steps, without, "cases without a step"),
        _equal(totals.steps, in_forms, "steps of the cases of all forms"),
        _equal(totals.steps, result.step_events.height, "steps of the log"),
        _equal(totals.events, totals.steps + other, "steps and other events"),
        _equal(other, _total(case_rows, pl.col("other_events")), "other events of all cases"),
        _equal(
            totals.cases_with_other_events,
            case_rows.filter(pl.col("other_events") > 0).height,
            "cases with other events",
        ),
        (
            "complete" not in totals.other_events and 0 not in totals.other_events.values(),
            "the other events by lifecycle value hold a completion or an empty count",
        ),
        (silent.is_empty(), f"{silent.height} cases without any event"),
    ]


def _model_checks(result: Result, model: Model) -> list[Check]:
    return [
        (result.model_checksum == model.checksum, "the result names another model"),
        _equal(result.totals.model_states, model.states, "states of the model"),
        _equal(result.totals.shortest_run, model.shortest_run, "shortest run of the model"),
    ]


# --- activities ------------------------------------------------------------------------------


def _activity_checks(result: Result, model: Model) -> list[Check]:
    totals, rows = result.totals, result.activities
    names = rows.get_column("activity").to_list()
    encoded = [name.encode() for name in names]
    in_model = {name for name, inside in rows.select("activity", "in_model").iter_rows() if inside}
    # The steps of each activity counted again from the forms, its deviations from their rows.
    steps = (
        result.forms.select(
            pl.col("steps").alias("number"), pl.col("cases").cast(pl.Int64).alias("counted")
        )
        .explode("number")
        .group_by("number")
        .agg(pl.col("counted").sum())
    )
    compared = rows.join(steps, on="number", how="full", coalesce=True)
    wrong_steps = _failing(compared, pl.col("steps").fill_null(0) == pl.col("counted").fill_null(0))
    named = result.deviations.group_by(pl.col("activity_number").alias("number")).agg(
        *(
            expression
            for kind in KIND_NAMES.values()
            for expression in (
                (pl.col("kind") == kind).sum().alias(f"{kind}_rows"),
                pl.col("case_id").filter(pl.col("kind") == kind).n_unique().alias(f"{kind}_in"),
            )
        )
    )
    compared = rows.join(named, on="number", how="full", coalesce=True)
    wrong_deviations = _failing(
        compared,
        pl.all_horizontal(
            pl.col(stated).fill_null(-1) == pl.col(counted).fill_null(0)
            for kind in KIND_NAMES.values()
            for stated, counted in ((kind, f"{kind}_rows"), (f"{kind}_cases", f"{kind}_in"))
        ),
    )
    unused = _failing(rows, (pl.col("steps") > 0) | pl.col("in_model"))
    return [
        (_numbered(rows), "activity numbers are not complete and in order"),
        (
            all(before < after for before, after in pairwise(encoded)),
            "activity names are not unique and in byte order",
        ),
        (in_model == set(model.machine().activities), "the activities of the model differ"),
        (wrong_steps == 0, f"{wrong_steps} activities whose steps differ from the forms"),
        (
            wrong_deviations == 0,
            f"{wrong_deviations} activities whose deviations differ from the deviation rows",
        ),
        (unused == 0, f"{unused} activities that neither the log nor the model has"),
        _equal(totals.activities, rows.height, "activities"),
        _equal(
            totals.activities_not_in_model,
            rows.filter(~pl.col("in_model")).height,
            "activities that the model does not name",
        ),
        _equal(
            totals.activities_not_in_log,
            rows.filter(pl.col("steps") == 0).height,
            "activities without a step",
        ),
    ]


# --- forms -----------------------------------------------------------------------------------

# A step of a case, named without its instant: its activity, and which of the case's steps of
# that activity it is, by time and then source position. The instants come in time order and an
# alignment reads the steps of one activity in order, so the two ways name one event.
type _Which = tuple[int | None, int | None]

_NOTHING: _Which = (None, None)


@dataclass
class _Named:
    """What the alignments of the forms say, move by move, worked out from their rows."""

    # form_number, place, kind, activity_number, then activity and which step of it for the
    # event of an extra move and for the events before and after a missing one
    rows: list[tuple[int | str | None, ...]] = field(default_factory=list)
    invalid: int = 0  # alignments that are not valid, or have another cost


def _named_steps(result: Result, model: Model) -> _Named:
    named = _Named()
    names = result.activities.get_column("activity").to_list()
    machine = model.machine()
    aligned = result.forms.filter(
        pl.any_horizontal(pl.col("cost", "move_kinds", "move_activities").is_not_null())
    )
    for row in aligned.iter_rows(named=True):
        kinds, activities = row["move_kinds"], row["move_activities"]
        if not _valid(row, names, machine):
            named.invalid += 1
            continue
        taken: Counter[int] = Counter()
        reads: list[_Which] = [_NOTHING]  # what the moves read, in their order, between two ends
        for kind, activity in zip(kinds, activities, strict=True):
            if kind != MISSING:
                taken[activity] += 1
                reads.append((activity, taken[activity]))
        reads.append(_NOTHING)
        last = 0  # the place in ``reads`` of the last step read
        for place, (kind, activity) in enumerate(zip(kinds, activities, strict=True), start=1):
            last += kind != MISSING
            start = (row["number"], place, KIND_NAMES.get(kind), activity)
            if kind == EXTRA:
                named.rows.append((*start, *reads[last], *_NOTHING, *_NOTHING))
            elif kind == MISSING:
                named.rows.append((*start, *_NOTHING, *reads[last], *reads[last + 1]))
    return named


def _valid(row: Row, names: list[str], machine: Machine) -> bool:
    """The moves are an alignment in the sense of ADR-0045 and have the cost of the row."""
    kinds, activities, instants = row["move_kinds"], row["move_activities"], row["instants"]
    if row["cost"] is None or kinds is None or activities is None or len(kinds) != len(activities):
        return False
    if not set(kinds) <= {SYNCHRONOUS, EXTRA, MISSING} or not _known(activities, names):
        return False
    moves = list(zip(kinds, activities, strict=True))
    if row["cost"] != sum(kind != SYNCHRONOUS for kind in kinds):
        return False
    # The synchronous and extra moves are an admissible order: instant by instant its steps.
    read = [activity for kind, activity in moves if kind != MISSING]
    if len(read) != len(row["steps"]) or sum(instants) != len(read):
        return False
    start = 0
    for size in instants:
        if sorted(read[start : start + size]) != sorted(row["steps"][start : start + size]):
            return False
        start += size
    # The synchronous and missing moves are a run.
    state: int | None = machine.start
    for kind, activity in moves:
        if kind != EXTRA and state is not None:
            state = machine.next(state, names[activity - 1])
    return state is not None and machine.may_end(state)


def _known(numbers: list[int], names: list[str]) -> bool:
    return all(1 <= number <= len(names) for number in numbers)


def _form_checks(result: Result, model: Model, named: _Named) -> list[Check]:
    rows = result.forms
    names = result.activities.get_column("activity").to_list()
    misplaced = malformed = 0
    previous: tuple[tuple[int, ...], ...] = ()  # before every form, which has a step
    for row in rows.iter_rows(named=True):
        shape = _shape(row, names)
        if shape is None:
            malformed += 1
            continue
        misplaced += not previous < shape
        previous = shape
    outcomes = _failing(rows, _outcome_is_whole())
    costs = _failing(
        rows.filter(pl.col("cost").is_not_null()),
        pl.col("cost").is_between(1, pl.col("step_count") + model.shortest_run),
    )
    return [
        (_numbered(rows), "form numbers are not complete and in order"),
        (malformed == 0, f"{malformed} forms whose steps, instants and counts do not agree"),
        (misplaced == 0, f"{misplaced} forms repeated or out of form order"),
        (outcomes == 0, f"{outcomes} forms whose verdict, reason, mark or alignment do not agree"),
        (costs == 0, f"{costs} forms whose cost is not possible"),
        (named.invalid == 0, f"{named.invalid} forms whose alignment is not valid"),
    ]


def _shape(row: Row, names: list[str]) -> tuple[tuple[int, ...], ...] | None:
    """The form as numbers, or ``None`` when its columns contradict each other."""
    steps, instants = row["steps"], row["instants"]
    if not steps or not _known(steps, names) or len(steps) != row["step_count"]:
        return None
    if min(instants, default=0) < 1 or sum(instants) != len(steps) or row["cases"] < 1:
        return None
    shape = []
    start = 0
    for size in instants:
        shape.append(tuple(steps[start : start + size]))
        start += size
    several = any(instant[0] != instant[-1] for instant in shape)
    if several != row["order_dependent"] or any(list(i) != sorted(i) for i in shape):
        return None
    # With one admissible order a form is written with one step an instant (ADR-0039).
    return tuple(shape) if several or len(instants) == len(steps) else None


def _outcome_is_whole() -> pl.Expr:
    """One verdict, and beside it exactly the columns that ADR-0046 sets with it."""
    verdict, reason = pl.col("verdict"), pl.col("reason")
    deviating = verdict == DEVIATING
    limited = (reason == LIMIT).fill_null(value=False)
    several = pl.col("order_dependent")
    aligned = pl.col("cost").is_not_null()
    return pl.all_horizontal(
        verdict.is_in([CONFORMING, DEVIATING, UNDETERMINED]),
        reason.is_null() | reason.is_in([ORDER, LIMIT]),
        reason.is_not_null() == (verdict == UNDETERMINED),
        # One admissible order is a run or is none, and needs no budget.
        several | (verdict != UNDETERMINED),
        pl.col("limit_scope").is_null() | pl.col("limit_scope").is_in([FORM_SCOPE, RESULT_SCOPE]),
        pl.col("limit_scope").is_not_null() == limited,
        pl.col("may_be_incomplete").is_not_null() == deviating,
        pl.col("pairs").is_not_null() == (several & ~limited),
        pl.col("pairs").is_null() | (pl.col("pairs") >= 1),
        deviating | ~aligned,
        pl.col("move_kinds").is_not_null() == aligned,
        pl.col("move_activities").is_not_null() == aligned,
        pl.col("not_listed").is_null() | pl.col("not_listed").is_in([FORM_SCOPE, RESULT_SCOPE]),
        pl.col("not_listed").is_not_null() == (deviating & ~aligned),
    )


# --- budgets ---------------------------------------------------------------------------------


def _budget_checks(result: Result, model: Model) -> list[Check]:
    """Both budgets spent again in budget order, from what the forms say (ADR-0046)."""
    names = result.activities.get_column("activity").to_list()
    ordered = result.forms.sort(["cases", "number"], descending=[True, False])
    checked = _Spent(result.budgets.check_per_form, result.budgets.check_per_result)
    aligned = _Spent(result.budgets.alignment_per_form, result.budgets.alignment_per_result)
    stopped = False
    for row in ordered.iter_rows(named=True):
        if row["order_dependent"]:
            stopped = checked.check(row["pairs"], row["limit_scope"], stopped)
        if row["verdict"] == DEVIATING and _shape(row, names) is not None:
            form = as_form(names, row["steps"], row["instants"])
            most = aligned.per_form // model.states
            aligned.align(points(form, most) * model.states, row["not_listed"])
    return [
        (checked.wrong == 0, f"{checked.wrong} forms outside the budget of the checks"),
        (aligned.wrong == 0, f"{aligned.wrong} forms outside the budget of the alignments"),
        _equal(result.totals.check_pairs_used, checked.used, "pairs of the checks"),
        _equal(result.totals.alignment_size_used, aligned.used, "size of the alignments"),
    ]


class _Spent:
    """One budget: its value for a form, what is left for the result, and the outcomes that
    neither explains."""

    def __init__(self, per_form: int, per_result: int) -> None:
        self.per_form = per_form
        self.used = 0
        self.wrong = 0
        self._per_result = per_result

    @property
    def _left(self) -> int:
        return self._per_result - self.used

    def check(self, pairs: int | None, scope: str | None, stopped: bool) -> bool:
        """One form with several orders. Whether the check has stopped after it."""
        if scope == RESULT_SCOPE:
            # Its pairs are not known; that less than a form's budget was left is.
            self.wrong += not stopped and self._left >= self.per_form
            return True
        needed = self.per_form if scope == FORM_SCOPE else pairs or 0
        self.wrong += stopped or needed > min(self.per_form, self._left)
        self.used += needed
        return stopped

    def align(self, size: int, scope: str | None) -> None:
        expected = None
        if size > self.per_form:
            expected = FORM_SCOPE
        elif size > self._left:
            expected = RESULT_SCOPE
        self.wrong += scope != expected
        if scope is None:
            self.used += size


# --- cases and deviations --------------------------------------------------------------------


def _case_checks(result: Result) -> list[Check]:
    rows = result.cases
    copied = ("verdict", "reason", "limit_scope", "may_be_incomplete")
    unordered = _failing(
        rows.select("case_id", pl.col("case_id").shift(1).alias("before")).slice(1),
        pl.col("case_id") > pl.col("before"),
    )
    counted = (
        rows.filter(pl.col("form_number").is_not_null())
        .group_by(pl.col("form_number").alias("number"))
        .agg(pl.len().alias("rows"))
    )
    compared = result.forms.select("number", "cases").join(
        counted, on="number", how="full", coalesce=True
    )
    # A form without a case, and a case without its form, are null on one side: both fail.
    sizes = _failing(compared, pl.col("cases") == pl.col("rows"))
    beside = rows.join(
        result.forms.select(
            pl.col("number").alias("form_number"),
            *(pl.col(name).alias(f"form_{name}") for name in copied),
        ),
        on="form_number",
        how="left",
    )
    same = (pl.col(name).eq_missing(pl.col(f"form_{name}")) for name in copied)
    copies = _failing(beside, pl.all_horizontal(same))
    negative = _failing(rows, pl.col("other_events") >= 0)
    # The steps of each case, which are kept in the order of its form's steps. Without a step
    # both sides are null, and then the case has no form.
    taken = result.step_events.group_by("case").agg(pl.col("activity").alias("taken"))
    own = (
        rows.with_row_index("case")
        .select("case", "form_number")
        .join(taken, on="case", how="full", coalesce=True)
        .join(
            result.forms.select(pl.col("number").alias("form_number"), "steps"),
            on="form_number",
            how="left",
        )
    )
    others = _failing(own, pl.col("taken").eq_missing(pl.col("steps")))
    return [
        (unordered == 0, f"{unordered} cases repeated or out of byte order"),
        (sizes == 0, f"{sizes} forms whose cases differ from the case rows"),
        (others == 0, f"{others} cases whose steps are not those of their form"),
        (copies == 0, f"{copies} cases whose verdict, reason or mark is not their form's"),
        (negative == 0, f"{negative} cases with a negative count of other events"),
    ]


_EVENT_COLUMNS = {"event": "read", "before_event": "before", "after_event": "after"}


def _deviation_checks(result: Result, named: _Named) -> list[Check]:
    rows = result.deviations
    case_numbers = result.cases.with_row_index("case").select("case", "case_id", "form_number")
    # In the order of the rows, which is one of the things to check.
    placed = rows.join(case_numbers, on="case_id", how="left", maintain_order="left")
    ordered = placed.select(
        "case",
        "place",
        *(pl.col(name).shift(1).alias(f"last_{name}") for name in ("case", "place")),
    ).slice(1)
    unordered = _failing(
        ordered,
        (pl.col("case") > pl.col("last_case"))
        | ((pl.col("case") == pl.col("last_case")) & (pl.col("place") > pl.col("last_place"))),
    )
    costs = case_numbers.join(
        result.forms.select(pl.col("number").alias("form_number"), "cost"),
        on="form_number",
        how="left",
    ).join(placed.group_by("case").agg(pl.len().alias("rows")), on="case", how="left")
    counts = _failing(costs, pl.col("cost").fill_null(0) == pl.col("rows").fill_null(0))

    extra = placed.filter(pl.col("kind") == KIND_NAMES[EXTRA])
    strangers = extra.join(
        result.step_events,
        left_on=["case", "activity_number", "event"],
        right_on=["case", "activity", "event"],
        how="anti",
    ).height
    repeated = extra.height - extra.get_column("event").n_unique()
    differing = _differing(result, named, placed, case_numbers)
    return [
        (unordered == 0, f"{unordered} deviations repeated or out of their order"),
        (counts == 0, f"{counts} cases whose deviations are not as many as their cost"),
        (strangers == 0, f"{strangers} extra steps that are no step of their case and activity"),
        (repeated == 0, f"{repeated} extra steps named twice"),
        (differing == 0, f"{differing} deviations that differ from the alignment of their form"),
    ]


def _differing(
    result: Result, named: _Named, placed: pl.DataFrame, case_numbers: pl.DataFrame
) -> int:
    """The deviation rows that are not what the alignments say, events included."""
    schema: dict[str, pl.DataType] = {
        "form_number": pl.Int32(),
        "place": pl.Int32(),
        "wanted_kind": pl.String(),
        "wanted_activity": pl.Int32(),
    }
    for step in _EVENT_COLUMNS.values():
        schema |= {f"{step}_activity": pl.Int32(), f"{step}_which": pl.Int64()}
    wanted = case_numbers.select("case", "form_number").join(
        pl.DataFrame(named.rows, schema=schema, orient="row"), on="form_number", how="inner"
    )
    # Which step of its activity each step of a case is: by time, then source position.
    steps = result.step_events.select(
        "case",
        "activity",
        pl.int_range(1, pl.len() + 1, dtype=pl.Int64).over("case", "activity").alias("which"),
        pl.col("event").alias("source"),
    ).join(wanted.select("case").unique(), on="case", how="semi")
    for column, step in _EVENT_COLUMNS.items():
        wanted = wanted.join(
            steps.rename({"source": f"wanted_{column}"}),
            left_on=["case", f"{step}_activity", f"{step}_which"],
            right_on=["case", "activity", "which"],
            how="left",
        )
    both = placed.select("case", "place", "kind", "activity_number", *_EVENT_COLUMNS).join(
        wanted, on=["case", "place"], how="full", coalesce=True
    )
    return _failing(
        both,
        pl.all_horizontal(
            pl.col("kind") == pl.col("wanted_kind"),
            pl.col("activity_number") == pl.col("wanted_activity"),
            *(pl.col(name).eq_missing(pl.col(f"wanted_{name}")) for name in _EVENT_COLUMNS),
        ),
    )


# --- totals ----------------------------------------------------------------------------------


def _total_checks(result: Result) -> list[Check]:
    """Every count of cases from the case rows, of forms from the form rows, and the numbers
    behind both fitness figures from the cases and their forms."""
    totals = result.totals
    deviating = pl.col("verdict") == DEVIATING
    selections: list[tuple[str, int, int, pl.Expr]] = [
        ("conforming", totals.conforming, totals.forms_conforming, pl.col("verdict") == CONFORMING),
        ("deviating", totals.deviating, totals.forms_deviating, deviating),
        (
            "deviating and maybe incomplete",
            totals.deviating_may_be_incomplete,
            totals.forms_deviating_may_be_incomplete,
            deviating & pl.col("may_be_incomplete"),
        ),
        (
            "undetermined for the order",
            totals.undetermined_order,
            totals.forms_undetermined_order,
            pl.col("reason") == ORDER,
        ),
        (
            "undetermined for the limit of a form",
            totals.undetermined_limit_form,
            totals.forms_undetermined_limit_form,
            (pl.col("reason") == LIMIT) & (pl.col("limit_scope") == FORM_SCOPE),
        ),
        (
            "undetermined for the limit of the result",
            totals.undetermined_limit_result,
            totals.forms_undetermined_limit_result,
            (pl.col("reason") == LIMIT) & (pl.col("limit_scope") == RESULT_SCOPE),
        ),
        (
            "not listed for the limit of a form",
            totals.not_listed_form,
            totals.forms_not_listed_form,
            pl.col("not_listed") == FORM_SCOPE,
        ),
        (
            "not listed for the limit of the result",
            totals.not_listed_result,
            totals.forms_not_listed_result,
            pl.col("not_listed") == RESULT_SCOPE,
        ),
    ]
    cases = result.cases.join(
        result.forms.select(
            pl.col("number").alias("form_number"), "step_count", "cost", "not_listed"
        ),
        on="form_number",
        how="left",
    )
    checks = [_equal(totals.forms, result.forms.height, "forms")]
    for what, stated_cases, stated_forms, selected in selections:
        checks.append(_equal(stated_cases, cases.filter(selected).height, f"cases {what}"))
        checks.append(_equal(stated_forms, result.forms.filter(selected).height, f"forms {what}"))
    aligned = cases.filter((pl.col("verdict") == CONFORMING) | pl.col("cost").is_not_null())
    decided = (
        totals.conforming
        + totals.deviating
        + totals.undetermined_order
        + totals.undetermined_limit_form
        + totals.undetermined_limit_result
    )
    return [
        *checks,
        _equal(totals.cases - totals.cases_without_steps, decided, "cases with a verdict"),
        _equal(totals.aligned_cases, aligned.height, "cases of alignment fitness"),
        _equal(totals.alignment_cost, _total(aligned, pl.col("cost")), "cost of all alignments"),
        _equal(
            totals.alignment_worst,
            _total(aligned, pl.col("step_count").cast(pl.Int64) + totals.shortest_run),
            "worst cost of all alignments",
        ),
    ]
