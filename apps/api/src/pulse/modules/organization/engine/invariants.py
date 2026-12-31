"""What every analysis and every evaluation has to satisfy before it is stored (ADR-0050).

Each check recomputes something that ADR-0047 or ADR-0049 guarantees, from other rows than the
engine used where that is possible. A line in the answer means a bug, or events that are not the
dataset's: the job fails and stores nothing. The lines hold counts only, never a name, a case ID
or a value.

The log is not read again. So a wrong class with every sum intact stays unseen here, and so does
a wrong verdict whose columns agree with each other. The hand-written fixtures and the
independent reference are for that.
"""

from collections.abc import Iterator

import polars as pl

from pulse.modules.organization.engine.events import total
from pulse.modules.organization.engine.network import (
    CLASS_COLUMNS,
    NO_RESOURCE,
    NONE,
    ORDER_NOT_RECORDED,
    RETURNS,
    Network,
)
from pulse.modules.organization.engine.sla import (
    APPLICABLE,
    MICROSECONDS,
    NOT_APPLICABLE,
    OUTCOMES,
    Evaluation,
)

type _Check = tuple[bool, str]


def network_violations(network: Network, *, events: int, cases: int) -> list[str]:
    """Every broken invariant of an analysis. ``events`` and ``cases`` are the dataset's own."""
    checks = [
        _equal(network.totals.events, events, "events of the dataset"),
        _equal(network.totals.cases, cases, "cases of the dataset"),
        *_network_sums(network),
        *_network_totals(network),
        *_case_checks(network),
        *_return_checks(network),
        *_resource_checks(network),
        *_pair_checks(network),
        *_handover_checks(network),
    ]
    return [problem for holds, problem in checks if not holds]


def evaluation_violations(evaluation: Evaluation, *, events: int, cases: int) -> list[str]:
    """Every broken invariant of an evaluation, held against the dataset's own counts as well."""
    checks = [
        _equal(evaluation.totals.events, events, "events of the dataset"),
        _equal(evaluation.totals.cases, cases, "cases of the dataset"),
        *_evaluation_sums(evaluation),
        *_verdict_checks(evaluation),
    ]
    return [problem for holds, problem in checks if not holds]


# --- small helpers ---------------------------------------------------------------------------


def _failing(frame: pl.DataFrame, holds: pl.Expr) -> int:
    """The rows for which a condition is false or cannot be decided."""
    return frame.filter(~holds.fill_null(value=False)).height


def _equal(stated: int, counted: int, what: str) -> _Check:
    return stated == counted, f"{what}: {stated} stated, {counted} counted"


def _none(failing: int, what: str) -> _Check:
    return failing == 0, f"{failing} {what}"


def _unordered(frame: pl.DataFrame) -> int:
    """The cases that are repeated or out of byte order."""
    beside = frame.select("case_id", pl.col("case_id").shift(1).alias("before")).slice(1)
    return _failing(beside, pl.col("case_id") > pl.col("before"))


# --- the analysis: sums and totals -----------------------------------------------------------


def _network_sums(network: Network) -> Iterator[_Check]:
    """The identities that ADR-0047 states as a sum, between the totals alone."""
    totals = network.totals
    with_step = totals.cases - totals.cases_without_steps
    others = totals.other_events
    yield _equal(totals.events, totals.steps + sum(others.values()), "steps and other events")
    yield (
        "complete" not in others and 0 not in others.values(),
        "the other events by lifecycle value hold a completion or an empty count",
    )
    classes = (
        totals.handovers
        + totals.same_resource
        + totals.resource_not_recorded
        + totals.order_not_recorded
    )
    yield _equal(totals.steps - with_step, classes, "neighbouring pairs of the four classes")
    returns = (
        totals.cases_returning
        + totals.cases_return_order_not_recorded
        + totals.cases_not_returning
        + totals.cases_without_resource
    )
    yield _equal(with_step, returns, "cases with a step by class of return")


def _network_totals(network: Network) -> Iterator[_Check]:
    """Every total against the rows that it opens onto."""
    totals, rows = network.totals, network.cases
    steps, attributed = pl.col("steps"), pl.col("attributed_steps")
    returns = pl.col("returns")
    counted = {
        "steps": steps,
        "attributed_steps": attributed,
        "cases_without_steps": steps == 0,
        "cases_with_other_events": pl.col("other_events") > 0,
        "cases_without_resource": returns == NO_RESOURCE,
        "cases_with_unattributed_step": attributed < steps,
        **{name: pl.col(name) for name in CLASS_COLUMNS.values()},
        "cases_with_handover": pl.col("handovers") > 0,
        "cases_with_same_resource": pl.col("same_resource") > 0,
        "cases_with_resource_not_recorded": pl.col("resource_not_recorded") > 0,
        "cases_with_order_not_recorded": pl.col("order_not_recorded") > 0,
        "cases_returning": returns == RETURNS,
        "cases_return_order_not_recorded": returns == ORDER_NOT_RECORDED,
        "cases_not_returning": returns == NONE,
    }
    for name, value in counted.items():
        yield _equal(getattr(totals, name), total(rows, value), f"total {name}")
    others = total(rows, pl.col("other_events"))
    yield _equal(sum(totals.other_events.values()), others, "total other_events")
    yield _equal(totals.cases, rows.height, "total cases")
    yield _equal(totals.resources, network.resources.height, "total resources")
    yield _equal(totals.pairs, network.pairs.height, "total pairs")
    yield _equal(totals.handovers, network.handovers.height, "rows of handovers")
    directed = network.handovers.select("from_number", "to_number").n_unique()
    yield _equal(totals.handover_pairs, directed, "total handover_pairs")


# --- the analysis: cases and returns ---------------------------------------------------------


def _listed(cases: pl.DataFrame, column: str) -> pl.DataFrame:
    """The numbers of a list column, one a row, with their case."""
    return (
        cases.select("case_id", pl.col(column).alias("number"))
        .filter(pl.col("number").list.len() > 0)
        .explode("number")
    )


def _case_checks(network: Network) -> Iterator[_Check]:
    rows = network.cases
    steps, attributed = pl.col("steps"), pl.col("attributed_steps")
    held = pl.col("resources").list.len()
    classes = pl.sum_horizontal(CLASS_COLUMNS.values())
    counts = ("steps", "attributed_steps", "other_events", *CLASS_COLUMNS.values())
    listed = _listed(rows, "resources")
    known = pl.col("number").is_between(1, network.resources.height)
    yield _none(_unordered(rows), "cases repeated or out of byte order")
    yield _none(
        _failing(rows, pl.all_horizontal(pl.col(name) >= 0 for name in counts)),
        "cases with a negative count",
    )
    yield _none(
        _failing(rows, classes == pl.max_horizontal(steps - 1, 0)),
        "cases whose neighbouring pairs are not one less than their steps",
    )
    yield _none(
        _failing(rows, (attributed <= steps) & (held <= attributed)),
        "cases with more attributed steps than steps, or more resources than those",
    )
    yield _none(
        _failing(rows, (held == 0) == (attributed == 0)),
        "cases whose resources do not agree with their attributed steps",
    )
    yield _none(_failing(listed, known), "resources of a case that the result does not have")


def _return_checks(network: Network) -> Iterator[_Check]:
    rows = network.cases
    returned, may = pl.col("returned_to").list.len(), pl.col("may_return_to").list.len()
    expected = (
        pl.when(pl.col("steps") == 0)
        .then(pl.lit(None, dtype=pl.String))
        .when(pl.col("attributed_steps") == 0)
        .then(pl.lit(NO_RESOURCE))
        .when(returned > 0)
        .then(pl.lit(RETURNS))
        .when(may > 0)
        .then(pl.lit(ORDER_NOT_RECORDED))
        .otherwise(pl.lit(NONE))
    )
    held = _listed(rows, "resources")
    recorded, possible = _listed(rows, "returned_to"), _listed(rows, "may_return_to")
    key = ["case_id", "number"]
    foreign = pl.concat([recorded, possible]).join(held, on=key, how="anti")
    both = recorded.join(possible, on=key, how="semi")
    yield _none(
        _failing(rows, pl.col("returns").eq_missing(expected)),
        "cases whose class of return is not that of their lists",
    )
    yield _none(foreign.height, "returns to a resource that the case does not have")
    yield _none(both.height, "returns that are both recorded and not")
    unsorted = 0
    for frame in (held, recorded, possible):
        same = pl.col("case_id") == pl.col("case_id").shift(1)
        rising = pl.col("number") > pl.col("number").shift(1)
        unsorted += frame.select((same & ~rising).sum()).item() or 0
    yield _none(unsorted, "resources repeated or out of order in the lists of a case")


# --- the analysis: resources, pairs and handovers --------------------------------------------


def _differing(rows: pl.DataFrame, column: str, named: pl.DataFrame) -> int:
    """The resources whose count is not the number of rows that name them."""
    counted = named.group_by("number").agg(pl.len().alias("counted"))
    compared = rows.select("number", column).join(counted, on="number", how="full", coalesce=True)
    return _failing(compared, pl.col(column) == pl.col("counted").fill_null(0))


def _resource_checks(network: Network) -> Iterator[_Check]:
    rows, cases = network.resources, network.cases
    names = rows.get_column("name")
    yield _none(
        _failing(rows, pl.col("number") == pl.int_range(1, pl.len() + 1)),
        "resources whose numbers are not complete and in order",
    )
    yield (
        names.null_count() == 0 and names.n_unique() == rows.height,
        "the names of the resources are not distinct",
    )
    # A number follows the first case, so the first cases do not fall as the numbers rise.
    held = _listed(cases, "resources")
    first = held.group_by("number").agg(pl.col("case_id").min().alias("first")).sort("number")
    yield (
        first.get_column("first").is_sorted(),
        "the resources are not numbered by first appearance",
    )
    yield _equal(
        network.totals.attributed_steps, total(rows, pl.col("steps")), "steps of all resources"
    )
    yield _none(
        _failing(rows, (pl.col("cases") >= 1) & (pl.col("steps") >= pl.col("cases"))),
        "resources with fewer steps than cases, or without a case",
    )
    pairs, handovers = network.pairs, network.handovers
    ends = pl.concat([pairs.select(pl.col(end).alias("number")) for end in ("a", "b")])
    opened = {
        "cases": held,
        "cases_returned_to": _listed(cases, "returned_to"),
        "cases_may_return_to": _listed(cases, "may_return_to"),
        "handovers_out": handovers.select(pl.col("from_number").alias("number")),
        "handovers_in": handovers.select(pl.col("to_number").alias("number")),
        "partners": ends,
    }
    for column, named in opened.items():
        yield _none(
            _differing(rows, column, named), f"resources whose {column} differ from the rows"
        )


def _pair_checks(network: Network) -> Iterator[_Check]:
    rows = network.pairs
    a, b = pl.col("a"), pl.col("b")
    before = (a.shift(1) < a) | ((a.shift(1) == a) & (b.shift(1) < b))
    both = pl.col("handovers_ab") + pl.col("handovers_ba")
    yield _none(
        _failing(rows, (a >= 1) & (a < b) & (b <= network.resources.height)),
        "pairs that are not two resources, the smaller number first",
    )
    yield _none(
        _failing(rows.with_columns(before.alias("before")).slice(1), pl.col("before")),
        "pairs repeated or out of order",
    )
    yield _none(
        _failing(rows, pl.col("handovers") == both),
        "pairs whose handovers are not the sum of both directions",
    )
    yield _none(_failing(rows, pl.col("cases") >= 1), "pairs without a common case")
    for column, giver, receiver in (("handovers_ab", "a", "b"), ("handovers_ba", "b", "a")):
        named = network.handovers.rename({"from_number": giver, "to_number": receiver})
        counted = named.filter(a < b).group_by("a", "b").agg(pl.len().alias("counted"))
        compared = rows.select("a", "b", column).join(
            counted, on=["a", "b"], how="full", coalesce=True
        )
        yield _none(
            _failing(compared, pl.col(column) == pl.col("counted").fill_null(0)),
            f"pairs whose {column} differ from the rows",
        )
    yield _none(_common_cases_differ(network), "resources whose common cases do not add up")


def _common_cases_differ(network: Network) -> int:
    """The resources for which the common cases of their pairs are not what their cases give:
    in each case of a resource, one for every other resource of that case."""
    cases = pl.col("cases").cast(pl.Int64)
    ends = [network.pairs.select(pl.col(end).alias("number"), cases) for end in ("a", "b")]
    of_pairs = pl.concat(ends).group_by("number").agg(pl.col("cases").sum().alias("stated"))
    others = pl.col("resources").list.len().cast(pl.Int64) - 1
    of_cases = (
        network.cases.select(others.alias("others"), pl.col("resources").alias("number"))
        .filter(pl.col("others") >= 0)
        .explode("number")
        .group_by("number")
        .agg(pl.col("others").sum().alias("counted"))
    )
    compared = of_pairs.join(of_cases, on="number", how="full", coalesce=True)
    return _failing(compared, pl.col("stated").fill_null(0) == pl.col("counted").fill_null(0))


def _handover_checks(network: Network) -> Iterator[_Check]:
    rows, cases = network.handovers, network.cases
    case, place = pl.col("case_id"), pl.col("place")
    before = (case.shift(1) < case) | ((case.shift(1) == case) & (place.shift(1) < place))
    held = _listed(cases, "resources")
    named = pl.concat(
        [rows.select("case_id", pl.col(f"{end}_number").alias("number")) for end in ("from", "to")]
    )
    beside = rows.join(cases.select("case_id", "steps"), on="case_id", how="left")
    counted = rows.group_by("case_id").agg(pl.len().alias("counted"))
    compared = cases.select("case_id", "handovers").join(
        counted, on="case_id", how="full", coalesce=True
    )
    records = [rows.get_column(f"{end}_record") for end in ("from", "to")]
    once = all(record.n_unique() == rows.height for record in records)
    apart = _failing(rows, pl.col("from_record") != pl.col("to_record")) == 0
    yield _none(
        _failing(rows.with_columns(before.alias("before")).slice(1), pl.col("before")),
        "handovers repeated or out of order",
    )
    yield _none(
        _failing(rows, pl.col("from_number") != pl.col("to_number")),
        "handovers from a resource to itself",
    )
    yield _none(
        _failing(beside, place.is_between(1, pl.col("steps") - 1)),
        "handovers at a place that their case does not have",
    )
    yield _none(
        named.join(held, on=["case_id", "number"], how="anti").height,
        "ends of a handover that are no resource of its case",
    )
    yield _none(
        _failing(compared, pl.col("handovers") == pl.col("counted").fill_null(0)),
        "cases whose handovers differ from the rows",
    )
    yield (once and apart, "a record is named twice at one end, or at both ends of a handover")


# --- the evaluation --------------------------------------------------------------------------


def _with_outcome(evaluation: Evaluation) -> pl.DataFrame:
    """The case rows with the outcome that their verdict and detail name, or null."""
    outcomes = pl.DataFrame(
        [(name, verdict, detail) for name, (verdict, detail) in OUTCOMES.items()],
        schema={"outcome": pl.String, "verdict": pl.String, "detail": pl.String},
        orient="row",
    )
    return evaluation.cases.join(
        outcomes, on=["verdict", "detail"], how="left", nulls_equal=True, maintain_order="left"
    )


def _evaluation_sums(evaluation: Evaluation) -> Iterator[_Check]:
    """The identities that ADR-0049 states as a sum, and every total against the case rows."""
    totals, rows = evaluation.totals, _with_outcome(evaluation)
    outside = totals.no_start + totals.not_applicable + totals.undetermined_attribute
    yield _equal(totals.cases, outside + totals.applicable, "cases of the four groups")
    yield (0 <= totals.steps <= totals.events, "more steps than events")
    first = totals.changed_applicable <= totals.applicable
    second = totals.changed_not_applicable <= totals.not_applicable
    yield (first and second, "more changed cases than cases on a side")
    yield _equal(totals.cases, rows.height, "total cases")
    outcome, changed = pl.col("outcome"), pl.col("attribute_changed")
    for name in OUTCOMES:
        yield _equal(getattr(totals, name), total(rows, outcome == name), f"total {name}")
    for name, side in (
        ("changed_applicable", APPLICABLE),
        ("changed_not_applicable", NOT_APPLICABLE),
    ):
        yield _equal(
            getattr(totals, name), total(rows, changed & outcome.is_in(side)), f"total {name}"
        )


def _verdict_checks(evaluation: Evaluation) -> Iterator[_Check]:
    """Each row on its own: a verdict, and exactly the columns that it rests on."""
    rows = _with_outcome(evaluation)
    outcome, shared = pl.col("outcome"), pl.col("end_at_start_instant")
    elapsed, limit = pl.col("elapsed_us"), evaluation.within_seconds * MICROSECONDS
    late = outcome == "breached_end_recorded"
    by_later_end = late | ((outcome == "met") & ~shared)
    within = pl.when(late).then(elapsed > limit).otherwise(elapsed.is_between(1, limit))
    ended = rows.filter(elapsed.is_not_null())
    yield _none(_unordered(rows), "cases repeated or out of byte order")
    yield _none(rows.get_column("outcome").null_count(), "cases without a verdict of the record")
    yield _none(
        _failing(
            rows,
            pl.all_horizontal(
                pl.col(name).is_not_null() == (outcome != "no_start")
                for name in ("start_record", "start_us")
            ),
        ),
        "cases whose start does not agree with their verdict",
    )
    yield _none(
        _failing(
            rows,
            pl.all_horizontal(
                pl.col(name).is_not_null() == by_later_end
                for name in ("end_record", "end_us", "elapsed_us")
            ),
        ),
        "cases whose end does not agree with their verdict",
    )
    yield _none(
        _failing(ended, elapsed == pl.col("end_us") - pl.col("start_us")),
        "cases whose elapsed time is not the end less the start",
    )
    yield _none(_failing(ended, within), "cases whose elapsed time contradicts their verdict")
    yield _none(
        _failing(
            rows, pl.col("last_record").is_not_null() == (outcome == "breached_end_not_recorded")
        ),
        "cases whose last record does not agree with their verdict",
    )
    without = ("no_start", "breached_end_recorded", "breached_end_not_recorded", "open")
    alone = outcome.is_in(without)
    yield _none(
        _failing(rows, ~(alone & shared) & (shared | (outcome != "undetermined_order"))),
        "cases whose end at the start's instant contradicts their verdict",
    )
    sided = outcome.is_in(APPLICABLE + NOT_APPLICABLE)
    yield _none(
        _failing(rows, ~pl.col("attribute_changed") | sided),
        "cases that carry the mark of a change without a side",
    )
