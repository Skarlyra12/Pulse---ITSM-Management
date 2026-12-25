"""The conformance engine against the hand-calculated logs, its budgets, its determinism, its
canonical form and its invariants (ADR-0045, ADR-0046).

Expected values are worked out by hand from the records: those of the fixtures by their author,
those written here in the comment beside them. Two checksums are pinned; the note above them says
what a change of one means.
"""

import csv
import json
import os
import random
import subprocess
import sys
from collections.abc import Callable
from dataclasses import asdict, replace
from datetime import UTC, datetime, timedelta
from functools import cache
from itertools import permutations
from pathlib import Path
from typing import Any

import polars as pl
import pytest

from pulse.modules.conformance.engine import (
    ACTIVITY_SCHEMA,
    CASE_SCHEMA,
    DEVIATION_SCHEMA,
    EXTRA,
    FORM_SCHEMA,
    MISSING,
    SYNCHRONOUS,
    Budgets,
    Check,
    Form,
    Machine,
    Model,
    ModelLimits,
    Result,
    TooManyDeviationsError,
    align,
    align_forms,
    assemble,
    check,
    check_forms,
    conformance,
    points,
    read_document,
    violations,
)
from pulse.modules.conformance.engine import result as result_stages
from pulse.modules.conformance.engine.forms import forms
from pulse.modules.conformance.engine.verdicts import PROGRESS_EVERY

SYNTHETIC = Path(__file__).resolve().parents[4] / "datasets" / "synthetic"
FIXTURES = SYNTHETIC / "conformance-fixtures"
START = datetime(2026, 3, 2, 9, 0, tzinfo=UTC)

LIMITS = ModelLimits(
    max_bytes=262_144, max_blocks=1_000, max_depth=32, max_states=10_000, max_field_length=4_096
)
# The initial values of ADR-0046.
BUDGETS = Budgets(100_000, 10_000_000, 1_000_000, 20_000_000)

# case, activity, lifecycle, timestamp; the source position is the place in the list
Event = tuple[str, str, str | None, datetime]


def frame(events: list[Event]) -> pl.DataFrame:
    """The events as ``read_trace_events`` returns them."""
    return pl.DataFrame(
        [(*event, position) for position, event in enumerate(events, start=1)],
        schema={
            "case_id": pl.String,
            "activity": pl.String,
            "lifecycle": pl.String,
            "timestamp": pl.Datetime("us", "UTC"),
            "source_sequence": pl.Int64,
        },
        orient="row",
    )


def read(path: Path) -> list[Event]:
    with path.open(newline="", encoding="utf-8") as handle:
        return [
            (
                row["case_id"],
                row["activity"],
                row["lifecycle"] or None,
                datetime.fromisoformat(row["timestamp"]).astimezone(UTC),
            )
            for row in csv.DictReader(handle)
        ]


def written(case: str, *instants: str) -> list[Event]:
    """A case with these instants an hour apart, each a list of one-word activities."""
    return [
        (case, activity, None, START + timedelta(hours=hour))
        for hour, instant in enumerate(instants)
        for activity in instant.split()
    ]


def activity(name: str) -> dict[str, Any]:
    return {"activity": name}


def model_of(block: dict[str, Any]) -> Model:
    document = {"format": "pulse-process-model", "version": 1, "name": "x", "model": block}
    return read_document(json.dumps(document).encode(), LIMITS)


def sequence_of(names: str) -> Model:
    return model_of({"sequence": [activity(name) for name in names.split()]})


def nothing() -> None:
    """No lease to renew."""


def checked(events: list[Event], model: Model, budgets: Budgets = BUDGETS) -> Result:
    """The result, after its invariants held, also against the events' own counts."""
    result = conformance(frame(events), model, budgets, nothing)
    cases = len({event[0] for event in events})
    assert violations(result, model, events=len(events), cases=cases) == []
    return result


# --- the hand-calculated fixtures ----------------------------------------------------------


@cache
def expected_of(name: str) -> dict[str, Any]:
    text = (FIXTURES / name / "expected.json").read_text(encoding="utf-8")
    expected: dict[str, Any] = json.loads(text)
    return expected


@cache
def fixture_model(name: str) -> Model:
    return read_document((FIXTURES / name / "model.json").read_bytes(), LIMITS)


def fixture_events(name: str, file: str = "events.csv") -> list[Event]:
    return read(FIXTURES / name / file)


def budgets_of(run: dict[str, Any]) -> Budgets:
    pairs, size = run["budgets"]["check"], run["budgets"]["alignment"]
    return Budgets(pairs["per_form"], pairs["per_result"], size["per_form"], size["per_result"])


LOGS = sorted(
    path.parent.name
    for path in FIXTURES.glob("*/expected.json")
    if "runs" in expected_of(path.parent.name)
)
RUNS = [(name, at) for name in LOGS for at in range(len(expected_of(name)["runs"]))]


def test_every_log_fixture_is_covered() -> None:
    assert len(LOGS) == 15
    # 11 and 10 in the two budget fixtures, 2 in two others, and 1 in each of the other 11.
    assert len(RUNS) == 36


def expected_tables(name: str, at: int) -> dict[str, list[dict[str, Any]]]:
    """The rows of one run. A later run of a budget fixture holds only what differs from the
    first one; the README of the fixtures says how the rest follows."""
    runs = expected_of(name)["runs"]
    first, run = runs[0], runs[at]
    if "forms" in run:
        return {key: run[key] for key in ("activities", "forms", "cases", "deviations")}
    changed = {form["number"]: form for form in run["forms_that_differ"]}
    form_rows = []
    for form in first["forms"]:
        row = form | changed.get(form["number"], {})
        if row["cost"] is None:
            row |= {"move_kinds": None, "move_activities": None}
        form_rows.append(row)
    by_number = {row["number"]: row for row in form_rows}
    copied = ("verdict", "reason", "limit_scope", "may_be_incomplete")
    case_rows = [
        case | {column: by_number[case["form_number"]][column] for column in copied}
        for case in first["cases"]
    ]
    deviations = [row for row in first["deviations"] if row["case_id"] in run["deviation_cases"]]
    activities = []
    for row in first["activities"]:
        counts: dict[str, int] = {}
        for kind in ("extra", "missing"):
            naming = [
                deviation["case_id"]
                for deviation in deviations
                if (deviation["kind"], deviation["activity_number"]) == (kind, row["number"])
            ]
            counts |= {kind: len(naming), f"{kind}_cases": len(set(naming))}
        activities.append(row | counts)
    return {
        "activities": run.get("activities", activities),
        "forms": form_rows,
        "cases": case_rows,
        "deviations": deviations,
    }


def without_size(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The stored columns: a fixture also shows the points and the size of a form."""
    return [{key: row[key] for key in FORM_SCHEMA} for row in rows]


@pytest.mark.parametrize(("name", "at"), RUNS)
def test_a_log_fixture_gives_every_expected_value(name: str, at: int) -> None:
    run = expected_of(name)["runs"][at]
    tables = expected_tables(name, at)

    result = checked(fixture_events(name, run["events_file"]), fixture_model(name), budgets_of(run))

    assert asdict(result.totals) == run["result"]
    assert result.activities.to_dicts() == tables["activities"]
    assert result.forms.to_dicts() == without_size(tables["forms"])
    assert result.cases.to_dicts() == tables["cases"]
    assert result.deviations.to_dicts() == tables["deviations"]


@pytest.mark.parametrize("name", LOGS)
def test_the_points_and_sizes_are_those_counted_by_hand(name: str) -> None:
    model = fixture_model(name)
    for run in expected_of(name)["runs"]:
        for row in run.get("forms", []):
            if "points" not in row:
                continue
            form = shape_of(row["steps"], row["instants"])
            assert points(form) == row["points"]
            assert points(form) * model.states == row["size"]
            # A count that stops early has passed the limit, and one at the limit is exact.
            assert points(form, row["points"]) == row["points"]
            assert points(form, row["points"] - 1) > row["points"] - 1


def shape_of(steps: list[int], instants: list[int]) -> Form:
    """A form with a letter for each number: only equality matters to the number of points."""
    letters = iter(chr(ord("a") + step) for step in steps)
    return tuple(tuple(next(letters) for _ in range(size)) for size in instants)


def test_the_tables_have_the_columns_and_types_of_the_data_model() -> None:
    result = checked(fixture_events("itsm-incidents"), fixture_model("itsm-incidents"))

    assert dict(result.activities.schema) == ACTIVITY_SCHEMA
    assert dict(result.forms.schema) == FORM_SCHEMA
    assert dict(result.cases.schema) == CASE_SCHEMA
    assert dict(result.deviations.schema) == DEVIATION_SCHEMA


# --- the written order of same-instant events ----------------------------------------------


def test_a_rewritten_instant_changes_the_named_events_and_nothing_else() -> None:
    name = "same-instant-rewritten"
    model = fixture_model(name)
    rewritten = expected_of(name)["rewritten"]

    first = checked(fixture_events(name), model)
    second = checked(fixture_events(name, rewritten["events_file"]), model)

    assert second.totals == first.totals
    for table in ("activities", "forms", "cases"):
        assert getattr(second, table).equals(getattr(first, table))
    assert second.deviations.to_dicts() == rewritten["deviations"]
    decided = ["case_id", "place", "kind", "activity_number"]
    assert second.deviations.select(decided).equals(first.deviations.select(decided))
    # The positions do differ here, and with them the checksum: they belong to the file.
    assert not second.deviations.equals(first.deviations)
    assert second.checksum() != first.checksum()


@pytest.mark.parametrize("name", LOGS)
def test_no_order_inside_an_instant_changes_what_the_forms_decide(name: str) -> None:
    """The events at one instant of a case exchange their places in the file, at every budget
    of the fixture."""
    model = fixture_model(name)
    events = fixture_events(name)
    order = random.Random(6)  # noqa: S311 - a repeatable order, not a secret
    for run in expected_of(name)["runs"]:
        if run["events_file"] != "events.csv":
            continue
        budgets = budgets_of(run)
        first = checked(events, model, budgets)
        for _ in range(5):
            places: dict[tuple[str, datetime], list[int]] = {}
            for at, event in enumerate(events):
                places.setdefault((event[0], event[3]), []).append(at)
            other = list(events)
            for same in places.values():
                for at, source in zip(same, order.sample(same, len(same)), strict=True):
                    other[at] = events[source]
            second = checked(other, model, budgets)
            assert second.totals == first.totals
            assert second.activities.equals(first.activities)
            assert second.forms.equals(first.forms)
            assert second.cases.equals(first.cases)
            decided = ["case_id", "place", "kind", "activity_number"]
            assert second.deviations.select(decided).equals(first.deviations.select(decided))


def test_equal_steps_of_an_instant_are_named_in_source_order() -> None:
    # A, then B three times at one instant, in a model that allows one B. The first B of the
    # file is synchronous, the second and the third are extra: records 3 and 4.
    events = written("C1", "A", "B B B")
    result = checked(events, sequence_of("A B"))

    assert result.deviations.select("kind", "event").rows() == [("extra", 3), ("extra", 4)]


# --- forms ---------------------------------------------------------------------------------


def test_a_case_with_one_admissible_order_is_written_with_one_step_an_instant() -> None:
    # ADR-0039: B twice at one instant and B at two instants are one form when no instant of the
    # case holds two different activities. Beside {A, C} the instants stay as recorded.
    model = sequence_of("A B")
    result = checked(
        [
            *written("C1", "A", "B B"),
            *written("C2", "A", "B", "B"),
            *written("C3", "A C", "B B"),
            *written("C4", "A C", "B", "B"),
        ],
        model,
    )

    # Numbers: A 1, B 2, C 3. (A) comes before (A, C); after it (B) comes before (B, B).
    rows = result.forms.select("steps", "instants", "cases", "order_dependent").rows()
    assert rows == [
        ([1, 2, 2], [1, 1, 1], 2, False),
        ([1, 3, 2, 2], [2, 1, 1], 1, True),
        ([1, 3, 2, 2], [2, 2], 1, True),
    ]
    assert result.cases.get_column("form_number").to_list() == [1, 1, 3, 2]


def test_form_order_compares_instants_as_lists_and_a_beginning_comes_first() -> None:
    model = sequence_of("A B")
    # In form order by hand: (A); (A), (B); (A), (B, C); (A, A, B); (A, B); (A, B), (A); (B).
    # "C6" holds A twice beside B, so that its instant stays one.
    wanted = ["C1", "C2", "C3", "C6", "C4", "C5", "C7"]
    result = checked(
        [
            *written("C1", "A"),
            *written("C2", "A", "B"),
            *written("C3", "A", "C B"),
            *written("C4", "B A"),
            *written("C5", "B A", "A"),
            *written("C6", "A B A"),
            *written("C7", "B"),
        ],
        model,
    )

    by_form = result.cases.sort("form_number").get_column("case_id").to_list()
    assert by_form == wanted


def test_forms_number_the_steps_of_a_log_alone() -> None:
    found = forms(frame([*written("C1", "B", "A"), ("C1", "Z", "start", START)]))

    assert found.activities.rows() == [(1, "A", 1), (2, "B", 1)]
    assert found.other_events == {"start": 1}


def test_the_stages_one_by_one_give_the_same_result() -> None:
    model = fixture_model("itsm-incidents")
    events = frame(fixture_events("itsm-incidents"))

    found = forms(events, model.machine().activities)
    checks = check_forms(found, model, BUDGETS, nothing)
    alignments = align_forms(found, checks, model, BUDGETS, nothing)
    result = assemble(found, checks, alignments, model, BUDGETS)

    assert result.checksum() == conformance(events, model, BUDGETS, nothing).checksum()


def test_forms_without_the_activities_of_the_model_are_refused_without_a_name() -> None:
    # The log has no step of Secret-B, which the alignment would name as missing.
    model = sequence_of("Secret-A Secret-B")
    events = frame(written("C1", "Secret-A"))
    whole = forms(events, model.machine().activities)
    checks = check_forms(whole, model, BUDGETS, nothing)
    alignments = align_forms(whole, checks, model, BUDGETS, nothing)

    found = forms(events)
    stages: list[Callable[[], object]] = [
        lambda: check_forms(found, model, BUDGETS, nothing),
        lambda: align_forms(found, checks, model, BUDGETS, nothing),
        lambda: assemble(found, checks, alignments, model, BUDGETS),
    ]
    for stage in stages:
        with pytest.raises(ValueError, match="without the activities of the model") as refused:
            stage()
        assert refused.value.args == ("the forms were made without the activities of the model",)


def test_events_without_a_needed_column_are_refused() -> None:
    with pytest.raises(ValueError, match="missing event columns: lifecycle"):
        forms(frame(written("C1", "A")).drop("lifecycle"))


# --- small and unusual logs ----------------------------------------------------------------


def test_an_empty_log_has_a_result_without_figures() -> None:
    result = checked([], sequence_of("B A"))

    assert result.activities.select("number", "activity", "steps").rows() == [
        (1, "A", 0),
        (2, "B", 0),
    ]
    assert result.forms.is_empty()
    assert result.cases.is_empty()
    assert result.deviations.is_empty()
    assert result.totals.events == result.totals.cases == 0
    assert result.totals.activities_not_in_log == 2
    assert result.totals.case_fitness is None
    assert result.totals.alignment_fitness is None


def test_a_log_of_starts_only_is_not_assessed() -> None:
    result = checked([("C1", "A", "start", START), ("C2", "Z", "start", START)], sequence_of("A"))

    assert result.totals.cases_without_steps == result.totals.cases == 2
    assert result.totals.other_events == {"start": 2}
    assert result.cases.get_column("verdict").to_list() == [None, None]
    # Z has no step, so it is no activity of the result.
    assert result.activities.get_column("activity").to_list() == ["A"]
    assert result.totals.case_fitness is None
    assert result.totals.alignment_fitness is None


def test_one_case_and_its_figures() -> None:
    result = checked(written("C1", "A", "C"), sequence_of("A B C"))

    # B is missing between records 1 and 2: cost 1, at worst 2 steps and a run of 3.
    assert result.deviations.rows() == [("C1", 2, "missing", 2, None, 1, 2)]
    assert result.totals.case_fitness == (0, 1)
    assert result.totals.alignment_fitness == (1, 5, 1)


def test_names_outside_ascii_are_ordered_by_their_bytes() -> None:
    # UTF-8: z is 7A, é C3 A9, the ligature EF AC 81, the emoji F0 9F 98 80. In UTF-16 the emoji
    # (D83D) would come before the ligature (FB01).
    names = ["\U0001f600", "\ufb01", "\u00e9", "z"]
    wanted = ["z", "\u00e9", "\ufb01", "\U0001f600"]
    model = model_of({"parallel": [activity(name) for name in names]})
    result = checked([("C\u00e9", "\U0001f600", None, START)], model)

    assert result.activities.get_column("activity").to_list() == wanted
    # The one step is synchronous and the three others are missing after it, in byte order.
    assert result.deviations.get_column("activity_number").to_list() == [1, 2, 3]
    assert result.cases.get_column("case_id").to_list() == ["C\u00e9"]


def test_a_long_case_is_walked_without_recursion() -> None:
    # A 5,000 times and then B, where the model wants any number of A and then C.
    model = model_of({"sequence": [{"repeat": activity("A")}, activity("C")]})
    events: list[Event] = [("C1", "A", None, START + timedelta(seconds=n)) for n in range(5_000)]
    events.append(("C1", "B", None, START + timedelta(hours=9)))
    result = checked(events, model)

    assert result.deviations.rows() == [
        ("C1", 5_001, "extra", 2, 5_001, None, None),
        ("C1", 5_002, "missing", 3, None, 5_001, None),
    ]


# --- the budgets ---------------------------------------------------------------------------


@pytest.mark.parametrize("name", LOGS)
def test_a_check_is_completed_at_its_pairs_and_not_one_below(name: str) -> None:
    model = fixture_model(name)
    names = {row["number"]: row["activity"] for row in expected_of(name)["runs"][0]["activities"]}
    for row in expected_of(name)["runs"][0]["forms"]:
        steps = iter(row["steps"])
        form = tuple(tuple(names[next(steps)] for _ in range(size)) for size in row["instants"])
        completed = Check(row["verdict"], row["reason"], row["may_be_incomplete"], row["pairs"])
        if row["pairs"] is None:  # one admissible order needs no budget
            assert check(model.machine(), form, 0) == completed
        else:
            assert check(model.machine(), form, row["pairs"]) == completed
            short = check(model.machine(), form, row["pairs"] - 1)
            assert short == Check("undetermined", "limit")


def wide_model(activities: int) -> Model:
    """One or more steps, each any of these activities: 2 states, the start and all others."""
    names = [activity(f"A{number:02}") for number in range(activities)]
    return model_of({"repeat": {"choice": names}})


def test_progress_is_called_inside_one_check() -> None:
    # 17 different steps at one instant. Every multiset of them is a point, and each is reached
    # in one state: 2 to the 17th pairs. Every order is a run.
    model = wide_model(17)
    form = (tuple(f"A{number:02}" for number in range(17)),)
    calls: list[int] = []

    found = check(model.machine(), form, 200_000, lambda: calls.append(1))

    assert found == Check("conforming", pairs=131_072)
    assert len(calls) == 131_072 // PROGRESS_EVERY == 1


def test_progress_is_called_inside_one_search() -> None:
    # 16 steps that the model allows in any order, and one that it does not name, at one
    # instant. The least cost is 1, and every multiset without the unknown step is reached at
    # cost 0: 65,536 nodes. Each is followed by one with the unknown step read, at cost 1.
    model = wide_model(16)
    names = [f"A{number:02}" for number in range(16)]
    calls: list[int] = []

    found = align(model.machine(), (("?", *names),), lambda: calls.append(1))

    # Synchronous before extra, and names in byte order: the unknown step comes last.
    assert found.cost == 1
    assert found.moves == (*((SYNCHRONOUS, name) for name in names), (EXTRA, "?"))
    assert len(calls) >= 1


def test_progress_is_called_between_forms() -> None:
    calls: list[int] = []
    events = fixture_events("budget-parallel")
    conformance(frame(events), fixture_model("budget-parallel"), BUDGETS, lambda: calls.append(1))

    # Seven forms are checked and five of them aligned.
    assert len(calls) >= 7 + 5


def test_a_form_far_beyond_the_size_budget_is_left_out_at_once() -> None:
    # 200 different steps at one instant: 2 to the 200th points. The check never gets past the
    # start, since the model names none of them, and the size is not counted to the end.
    events: list[Event] = [("C1", f"X{number:03}", None, START) for number in range(200)]
    result = checked(events, sequence_of("A B"))

    assert result.forms.select("verdict", "may_be_incomplete", "pairs", "not_listed").rows() == [
        ("deviating", False, 1, "form")
    ]
    assert points((tuple(f"X{number:03}" for number in range(200)),)) == 2**200


# --- the limit on deviation rows -------------------------------------------------------------


def several_deviating_forms() -> tuple[list[Event], Model]:
    """Three deviating forms and a conforming one, against the sequence A B C. In budget order:

    - A C, three cases: B is missing, 1 each, so 3 rows;
    - A, two cases: B and C are missing, 2 each, so 4 rows, 7 in all;
    - X, one case: X is extra and A, B and C are missing, so 4 rows, 11 in all.

    A B C, one case, has no deviation. The cases are written with the last form first.
    """
    events = [
        *written("C1", "X"),
        *written("C2", "A", "B", "C"),
        *written("C3", "A"),
        *written("C4", "A"),
        *(event for case in ("C5", "C6", "C7") for event in written(case, "A", "C")),
    ]
    return events, sequence_of("A B C")


def test_a_result_with_exactly_the_limit_of_deviation_rows_is_the_result_without_one() -> None:
    events, model = several_deviating_forms()

    limited = conformance(frame(events), model, BUDGETS, nothing, max_deviation_rows=11)

    assert limited.deviations.height == 11
    assert limited.checksum() == checked(events, model).checksum()


def test_one_row_above_the_limit_is_refused_before_the_rows_of_that_form(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    events, model = several_deviating_forms()
    built: list[int] = []
    real = result_stages._deviations

    def recorded(*arguments: Any) -> Any:
        rows = real(*arguments)
        built.append(len(rows))
        return rows

    monkeypatch.setattr(result_stages, "_deviations", recorded)
    found = forms(frame(events), model.machine().activities)
    checks = check_forms(found, model, BUDGETS, nothing)

    with pytest.raises(TooManyDeviationsError) as refused:
        align_forms(found, checks, model, BUDGETS, nothing, max_deviation_rows=10)

    assert (refused.value.rows, refused.value.limit) == (11, 10)
    # The deviations of the first two forms, once per form, and none of the form that passed it.
    assert built == [1, 2]

    # The whole check hands the limit on, and never reaches the rows of the cases.
    monkeypatch.setattr(result_stages, "assemble", lambda *_: pytest.fail("rows were assembled"))
    with pytest.raises(TooManyDeviationsError) as again:
        conformance(frame(events), model, BUDGETS, nothing, max_deviation_rows=10)
    assert (again.value.rows, again.value.limit) == (11, 10)


@pytest.mark.parametrize(
    ("limit", "reached"),
    [(1, 3), (2, 3), (3, 7), (6, 7), (7, 11), (10, 11)],
)
def test_the_sum_is_the_one_up_to_the_form_that_passes_the_limit(limit: int, reached: int) -> None:
    events, model = several_deviating_forms()
    orders = [frame(events)]
    orders += [orders[0].sample(fraction=1.0, shuffle=True, seed=seed) for seed in (1, 2, 3)]

    for rows in orders:
        with pytest.raises(TooManyDeviationsError) as refused:
            conformance(rows, model, BUDGETS, nothing, max_deviation_rows=limit)
        assert (refused.value.rows, refused.value.limit) == (reached, limit)


def test_the_refusal_holds_two_numbers_and_no_name() -> None:
    events = written("Secret-Case", "Secret-Step")

    with pytest.raises(TooManyDeviationsError) as refused:
        conformance(frame(events), sequence_of("Secret-A"), BUDGETS, nothing, max_deviation_rows=1)

    # The step is extra and Secret-A is missing.
    assert vars(refused.value) == {"rows": 2, "limit": 1}
    assert "Secret" not in str(refused.value)


@pytest.mark.parametrize(("name", "at"), RUNS)
def test_the_rows_that_the_limit_counts_are_those_of_the_deviation_table(
    name: str, at: int
) -> None:
    run = expected_of(name)["runs"][at]
    events, model = frame(fixture_events(name, run["events_file"])), fixture_model(name)
    budgets = budgets_of(run)

    result = conformance(events, model, budgets, nothing)

    listed = result.forms.filter(verdict="deviating").drop_nulls("cost")
    rows = sum(cost * cases for cost, cases in listed.select("cost", "cases").iter_rows())
    assert rows == result.deviations.height
    if rows:  # and so the limit is exact: that many are accepted, and one fewer is not
        conformance(events, model, budgets, nothing, max_deviation_rows=rows)
        with pytest.raises(TooManyDeviationsError) as refused:
            conformance(events, model, budgets, nothing, max_deviation_rows=rows - 1)
        assert refused.value.limit == rows - 1 < refused.value.rows


def test_few_events_against_a_long_model_are_refused_at_the_initial_limit() -> None:
    # The shape of the finding: a sequence of 999 activities and cases of its first one. Each
    # case misses 998, so 1,002 cases have 999,996 rows and 1,003 cases have 1,000,994.
    model = sequence_of(" ".join(f"A{number:03}" for number in range(999)))
    events = frame([event for case in range(1_003) for event in written(f"C{case:04}", "A000")])

    with pytest.raises(TooManyDeviationsError) as refused:
        conformance(events, model, BUDGETS, nothing, max_deviation_rows=1_000_000)

    assert refused.value.rows == 1_000_994


# --- against every order and every alignment, tried one by one -------------------------------


def admissible_orders(form: Form) -> list[tuple[str, ...]]:
    orders: list[tuple[str, ...]] = [()]
    for instant in form:
        inside = sorted(set(permutations(instant)))
        orders = [(*order, *more) for order in orders for more in inside]
    return orders


def after(machine: Machine, steps: tuple[str, ...]) -> int | None:
    state: int | None = machine.start
    for step in steps:
        if state is None:
            return None
        state = machine.next(state, step)
    return state


def verdict_by_orders(machine: Machine, form: Form) -> tuple[str, bool | None]:
    ends = [after(machine, order) for order in admissible_orders(form)]
    runs = [state is not None and machine.may_end(state) for state in ends]
    if all(runs):
        return "conforming", None
    if any(runs):
        return "undetermined", None
    return "deviating", any(state is not None for state in ends)


def alignments_of(
    machine: Machine, order: tuple[str, ...], state: int, cost: int
) -> list[tuple[tuple[int, str], ...]]:
    """Every alignment of one order that costs exactly ``cost`` from ``state`` on."""
    found: list[tuple[tuple[int, str], ...]] = []
    if not order and cost == 0 and machine.may_end(state):
        found.append(())
    if order:
        target = machine.next(state, order[0])
        if target is not None:
            rest = alignments_of(machine, order[1:], target, cost)
            found.extend(((SYNCHRONOUS, order[0]), *moves) for moves in rest)
        if cost:
            rest = alignments_of(machine, order[1:], state, cost - 1)
            found.extend(((EXTRA, order[0]), *moves) for moves in rest)
    if cost:
        for name, target in machine.allowed(state).items():
            rest = alignments_of(machine, order, target, cost - 1)
            found.extend(((MISSING, name), *moves) for moves in rest)
    return found


def random_block(source: random.Random, depth: int) -> dict[str, Any]:
    kind = source.choice(["activity", "sequence", "choice", "parallel", "repeat", "optional"])
    if depth == 0 or kind == "activity":
        return activity(source.choice("ABC"))
    if kind == "optional":
        return {"optional": random_block(source, depth - 1)}
    if kind == "repeat":  # of a block without the empty run
        inner = random_block(source, depth - 1)
        return {"repeat": {"sequence": [activity(source.choice("ABC")), inner]}}
    parts = [random_block(source, depth - 1) for _ in range(source.randint(1, 3))]
    return {kind: parts}


def random_form(source: random.Random, machine: Machine) -> Form:
    """Up to five steps, most of them as the model allows, cut into instants anywhere. X is in no
    model. Names inside an instant are in no order: the engine has to put them in one."""
    instants: list[list[str]] = []
    state = machine.start
    for _ in range(source.randint(1, 5)):
        allowed = machine.allowed(state)
        if allowed and source.random() < 0.85:
            step = source.choice(list(allowed))
            state = allowed[step]
        else:
            step = source.choice("ABCX")
        if instants and source.random() < 0.5:
            instants[-1].append(step)
        else:
            instants.append([step])
    return tuple(tuple(source.sample(instant, len(instant))) for instant in instants)


def test_verdicts_and_alignments_agree_with_every_order_tried_one_by_one() -> None:
    """1,500 random models and forms: the verdict, the mark, the least cost and the first
    alignment of that cost."""
    source = random.Random(20261224)  # noqa: S311 - repeatable, not a secret
    seen: dict[tuple[str, bool | None], int] = {}
    for _ in range(1_500):
        model = model_of(random_block(source, 3))
        machine = model.machine()
        form = random_form(source, machine)
        found = check(machine, form, 100_000)
        assert (found.verdict, found.may_be_incomplete) == verdict_by_orders(machine, form)
        seen[found.verdict, found.may_be_incomplete] = 1 + seen.get(
            (found.verdict, found.may_be_incomplete), 0
        )

        aligned = align(machine, form)
        assert (aligned.cost == 0) == (found.verdict != "deviating")
        assert aligned.cost <= sum(map(len, form)) + model.shortest_run
        if aligned.cost > 3:  # too many alignments to list
            continue
        orders = admissible_orders(form)
        for cost in range(aligned.cost):
            assert not any(alignments_of(machine, order, machine.start, cost) for order in orders)
        listed = [
            moves
            for order in orders
            for moves in alignments_of(machine, order, machine.start, aligned.cost)
        ]
        assert aligned.moves == min(listed)
    # Every outcome occurs, so none of the comparisons above is empty.
    assert min(seen.values()) >= 50
    assert len(seen) == 4


# --- determinism ---------------------------------------------------------------------------


@pytest.mark.parametrize("name", LOGS)
def test_the_order_of_the_input_rows_does_not_matter(name: str) -> None:
    model = fixture_model(name)
    events = frame(fixture_events(name))
    wanted = conformance(events, model, BUDGETS, nothing).checksum()

    for seed in (1, 2, 3):
        shuffled = events.sample(fraction=1.0, shuffle=True, seed=seed)
        assert conformance(shuffled, model, BUDGETS, nothing).checksum() == wanted


def test_the_hash_seed_and_the_number_of_threads_do_not_matter() -> None:
    program = (
        "import sys; sys.path[:] = eval(sys.argv[1]);"
        "import test_conformance_engine as t;"
        "print(t.itsm_small().checksum())"
    )
    path = repr([str(Path(__file__).parent), *(entry for entry in sys.path if entry)])
    answers = {
        subprocess.run(  # noqa: S603 - this interpreter, with fixed arguments
            [sys.executable, "-c", program, path],
            env=os.environ | {"PYTHONHASHSEED": seed, "POLARS_MAX_THREADS": threads},
            capture_output=True,
            text=True,
            check=True,
        ).stdout.strip()
        for seed, threads in (("0", "1"), ("1", "4"), ("12345", "2"))
    }

    assert answers == {ITSM_SMALL_CHECKSUM}


# --- the canonical form and the pinned checksums -------------------------------------------

# The checksum of one fixture and of the committed ITSM log under the document of ADR-0044, at
# the initial budgets. They were taken from the engine once every fixture agreed with it, and
# they are not a proof of any value. A change of either means that a stored result would no
# longer be reproduced: the content, the order of its rows or the way it is written has changed.
# Then either the change is a mistake, or ``ALGORITHM_VERSION`` goes up with it and stored results
# stay readable as those of the earlier version (ADR-0046). Never update a value here alone.
ITSM_INCIDENTS_CHECKSUM = "5b05aa774dd0a2da67b159bdeef2309f4194f302daa31b18c57e592320607608"
ITSM_SMALL_CHECKSUM = "8bd20fe638add80352e38e6ecd02ab6dc2543003da7f4c3ec5593ff7c1e36826"


def itsm_small() -> Result:
    model = read_document((SYNTHETIC / "reference-models" / "itsm.json").read_bytes(), LIMITS)
    return checked(read(SYNTHETIC / "itsm-small" / "events.csv"), model)


def test_the_checksums_are_pinned() -> None:
    incidents = checked(fixture_events("itsm-incidents"), fixture_model("itsm-incidents"))

    assert incidents.checksum() == ITSM_INCIDENTS_CHECKSUM
    assert itsm_small().checksum() == ITSM_SMALL_CHECKSUM


def test_the_committed_itsm_log_has_the_verdicts_of_the_record() -> None:
    # ADR-0045, context: 70 of the 100 clean cases conform, and 30 depend on the order of
    # "Register incident" and "Categorise", which share a second.
    totals = itsm_small().totals

    assert (totals.conforming, totals.deviating, totals.undetermined_order) == (70, 0, 30)
    assert totals.cases_without_steps == 0
    assert totals.undetermined_limit_form == totals.undetermined_limit_result == 0


def test_the_checksum_covers_the_content_and_names_the_configuration() -> None:
    model = fixture_model("choice-after-a")
    events = fixture_events("choice-after-a")
    result = checked(events, model)

    content = result.canonical()
    assert content["algorithm"] == "conformance"
    assert content["algorithm_version"] == "1.0.0"
    assert content["schema_version"] == 1
    assert content["model_checksum"] == model.checksum
    # The configuration of the data model, section 3, word for word.
    assert content["config"] == json.loads(
        '{"alignment":{"cost":"unit","order":"synchronous_extra_missing_then_bytes",'
        '"per_form":1000000,"per_result":20000000},"check":{"per_form":100000,'
        '"per_result":10000000},"orders":"all_admissible_orders","steps":"completed_activities"}'
    )
    assert asdict(result.totals).items() <= content.items()

    # Another budget is another result, also when it changes no outcome.
    assert checked(events, model, replace(BUDGETS, check_per_form=99_999)).checksum() != (
        result.checksum()
    )
    changed = {
        "activities": ("steps", 9),
        "forms": ("cases", 9),
        "cases": ("other_events", 9),
        "deviations": ("place", 9),
    }
    for table, (column, value) in changed.items():
        assert cell(table, 0, column, value)(result).checksum() != result.checksum()


# --- the invariants ------------------------------------------------------------------------

Corrupt = Callable[[Result], Result]


def cell(table: str, row: int, column: str, value: object) -> Corrupt:
    """Another value in one cell of a table."""

    def corrupt(result: Result) -> Result:
        rows: pl.DataFrame = getattr(result, table)
        values = rows.get_column(column).to_list()
        assert values[row] != value
        values[row] = value
        series = pl.Series(column, values, dtype=rows.schema[column])
        changed: dict[str, Any] = {table: rows.with_columns(series)}
        return replace(result, **changed)

    return corrupt


def total(name: str, more: int = 1) -> Corrupt:
    """Another count in the result's own row."""

    def corrupt(result: Result) -> Result:
        changed: dict[str, Any] = {name: getattr(result.totals, name) + more}
        return replace(result, totals=replace(result.totals, **changed))

    return corrupt


def rows_of(table: str, change: Callable[[pl.DataFrame], pl.DataFrame]) -> Corrupt:
    def corrupt(result: Result) -> Result:
        changed: dict[str, Any] = {table: change(getattr(result, table))}
        return replace(result, **changed)

    return corrupt


def both(*changes: Corrupt) -> Corrupt:
    def corrupt(result: Result) -> Result:
        for change in changes:
            result = change(result)
        return result

    return corrupt


def lifecycle_values(values: dict[str, int]) -> Corrupt:
    return lambda result: replace(result, totals=replace(result.totals, other_events=values))


def lifecycle() -> tuple[Result, Model]:
    """Seven cases with every kind of event. Forms: 1 (Open) deviating, cost 2; 2 (Open, Close)
    deviating, cost 1; 3 conforming; 4 (Open, Work, Work, Close) deviating, cost 1. The deviation
    rows are those of L3, L6 twice and L7."""
    model = fixture_model("steps-and-lifecycle")
    return checked(fixture_events("steps-and-lifecycle"), model), model


def limited() -> tuple[Result, Model]:
    """Every scope of both budgets that a form can have. Budget order of the forms: 3, 4, 1, 2,
    5, 6. Checks at 5 a form and 14 in all: 3 (6 pairs) and 4 (6) are over the budget of a form,
    which leaves 4, and 2 (5) ends the check for itself and 6. Alignments at 11 a form: 5 (12)
    is over it."""
    model = fixture_model("budget-two-orders")
    return checked(fixture_events("budget-two-orders"), model, Budgets(5, 14, 11, 30)), model


def unlisted() -> tuple[Result, Model]:
    """The alignment budget at 30 a form and 30 in all: form 2 is aligned, 5 and 6 are not."""
    model = fixture_model("budget-two-orders")
    return checked(fixture_events("budget-two-orders"), model, Budgets(6, 18, 30, 30)), model


def alike() -> tuple[Result, Model]:
    """Two conforming forms with one case each, 1 (A) of C1 and 2 (B) of C2, and C3 without a
    step. C1 and C3 have one other event each."""
    model = model_of({"choice": [activity("A"), activity("B")]})
    begun: list[Event] = [("C1", "A", "start", START), ("C3", "A", "start", START)]
    return checked([*begun, *written("C1", "A"), *written("C2", "B")], model), model


def forms_exchanged(first: int, second: int) -> Corrupt:
    """Two cases with each other's form and what is copied from it. Every count still agrees."""

    def exchange(rows: pl.DataFrame) -> pl.DataFrame:
        order = list(range(rows.height))
        order[first], order[second] = second, first
        own = ["case_id", "other_events"]
        return rows.with_columns(rows.select(pl.exclude(own))[order])

    return rows_of("cases", exchange)


def an_unused_activity(rows: pl.DataFrame) -> pl.DataFrame:
    """One more activity, last in byte order, without a step and not in the model."""
    unused: dict[str, Any] = dict.fromkeys(rows.columns, 0)
    unused |= {"number": rows.height + 1, "activity": "Zebra", "in_model": False}
    return rows.vstack(pl.DataFrame([unused], schema=rows.schema))


CORRUPTIONS: list[tuple[str, Callable[[], tuple[Result, Model]], Corrupt, str]] = [
    # The cases and the events.
    (
        "cases of the forms",
        lifecycle,
        cell("forms", 0, "cases", 2),
        "cases of all forms and without a step: 7 stated, 8 counted",
    ),
    (
        "a step lost",
        lifecycle,
        rows_of("step_events", lambda rows: rows.slice(1)),
        "steps of the log: 16 stated, 15 counted",
    ),
    ("a case lost", lifecycle, rows_of("cases", lambda rows: rows.slice(1)), "cases: 7 stated"),
    ("cases", lifecycle, total("cases"), "cases: 8 stated"),
    ("without a step", lifecycle, total("cases_without_steps"), "cases without a step: 2"),
    ("steps", lifecycle, total("steps"), "steps of the cases of all forms: 17"),
    ("events", lifecycle, total("events"), "steps and other events: 28"),
    ("other of a case", lifecycle, cell("cases", 0, "other_events", 2), "other events of all"),
    ("negative", lifecycle, cell("cases", 0, "other_events", -1), "1 cases with a negative"),
    ("with other", lifecycle, total("cases_with_other_events"), "cases with other events: 7"),
    ("a completion", lifecycle, lifecycle_values({"complete": 11}), "hold a completion"),
    ("an empty count", lifecycle, lifecycle_values({"start": 11, "x": 0}), "or an empty count"),
    ("silent case", lifecycle, cell("cases", 3, "other_events", 0), "1 cases without any event"),
    # The model.
    ("model", lifecycle, lambda r: replace(r, model_checksum="0" * 64), "another model"),
    ("states", lifecycle, total("model_states"), "states of the model"),
    ("shortest run", lifecycle, total("shortest_run"), "shortest run of the model"),
    # The activities.
    ("activity number", lifecycle, cell("activities", 0, "number", 2), "activity numbers"),
    ("names", lifecycle, cell("activities", 0, "activity", "Zebra"), "names are not unique"),
    ("in the model", lifecycle, cell("activities", 0, "in_model", False), "of the model differ"),
    ("activity steps", lifecycle, cell("activities", 0, "steps", 4), "1 activities whose steps"),
    ("extra", lifecycle, cell("activities", 2, "extra", 2), "1 activities whose deviations"),
    ("missing", lifecycle, cell("activities", 2, "missing", 1), "1 activities whose deviations"),
    ("extra cases", lifecycle, cell("activities", 2, "extra_cases", 2), "whose deviations"),
    ("missing cases", lifecycle, cell("activities", 0, "missing_cases", 0), "whose deviations"),
    (
        "an unused activity",
        lifecycle,
        rows_of("activities", an_unused_activity),
        "1 activities that neither the log nor the model has",
    ),
    ("activities", lifecycle, total("activities"), "activities: 4 stated"),
    ("not in model", lifecycle, total("activities_not_in_model"), "the model does not name: 1"),
    ("not in log", lifecycle, total("activities_not_in_log"), "activities without a step: 1"),
    # The forms.
    ("form number", lifecycle, cell("forms", 0, "number", 2), "form numbers"),
    ("a step", lifecycle, cell("forms", 0, "steps", [1]), "1 forms whose alignment is not valid"),
    ("unknown step", lifecycle, cell("forms", 0, "steps", [9]), "1 forms whose steps, instants"),
    ("step count", lifecycle, cell("forms", 0, "step_count", 2), "1 forms whose steps, instants"),
    ("instants", lifecycle, cell("forms", 1, "instants", [2]), "1 forms whose steps, instants"),
    ("several", limited, cell("forms", 0, "order_dependent", True), "1 forms whose steps, inst"),
    ("unsorted", limited, cell("forms", 1, "steps", [2, 1]), "1 forms whose steps, instants"),
    ("form order", limited, cell("forms", 0, "steps", [3, 3, 3]), "1 forms repeated or out"),
    ("form cases", lifecycle, cell("forms", 0, "cases", 2), "1 forms whose cases differ"),
    ("forms", lifecycle, total("forms"), "forms: 5 stated"),
    # Verdict, reason, scope, mark, pairs and alignment beside each other.
    ("verdict", lifecycle, cell("forms", 2, "verdict", "fits"), "1 forms whose verdict"),
    ("no verdict", lifecycle, cell("forms", 2, "verdict", None), "1 forms whose verdict"),
    ("reason", lifecycle, cell("forms", 2, "reason", "order"), "1 forms whose verdict"),
    ("no reason", limited, cell("forms", 2, "reason", None), "1 forms whose verdict"),
    ("scope", limited, cell("forms", 2, "limit_scope", None), "1 forms whose verdict"),
    ("mark", lifecycle, cell("forms", 0, "may_be_incomplete", None), "1 forms whose verdict"),
    ("a mark", lifecycle, cell("forms", 2, "may_be_incomplete", True), "1 forms whose verdict"),
    ("pairs of one order", lifecycle, cell("forms", 2, "pairs", 4), "1 forms whose verdict"),
    ("no pairs", unlisted, cell("forms", 5, "pairs", None), "1 forms whose verdict"),
    ("pairs at a limit", limited, cell("forms", 2, "pairs", 6), "1 forms whose verdict"),
    ("not listed", lifecycle, cell("forms", 0, "not_listed", "form"), "1 forms whose verdict"),
    ("not said why", unlisted, cell("forms", 4, "not_listed", None), "1 forms whose verdict"),
    (
        "one order undetermined",
        lifecycle,
        both(cell("forms", 2, "verdict", "undetermined"), cell("forms", 2, "reason", "order")),
        "1 forms whose verdict",
    ),
    (
        "a conforming form aligned",
        lifecycle,
        both(
            cell("forms", 2, "cost", 1),
            cell("forms", 2, "move_kinds", [0, 0, 0]),
            cell("forms", 2, "move_activities", [2, 3, 1]),
        ),
        "1 forms whose verdict",
    ),
    # The alignments.
    ("cost 0", lifecycle, cell("forms", 0, "cost", 0), "1 forms whose cost is not possible"),
    ("cost too high", lifecycle, cell("forms", 0, "cost", 5), "1 forms whose cost is not possib"),
    ("cost", lifecycle, cell("forms", 0, "cost", 3), "1 forms whose alignment is not valid"),
    ("kinds", lifecycle, cell("forms", 0, "move_kinds", [0, 2]), "alignment is not valid"),
    ("a kind", lifecycle, cell("forms", 0, "move_kinds", [0, 2, 3]), "alignment is not valid"),
    ("no run", lifecycle, cell("forms", 0, "move_activities", [2, 1, 3]), "alignment is not val"),
    ("not the steps", lifecycle, cell("forms", 0, "move_kinds", [2, 0, 2]), "alignment is not v"),
    ("no end", lifecycle, cell("forms", 0, "move_kinds", [0, 2, 1]), "alignment is not valid"),
    # The budgets.
    ("pairs used", limited, total("check_pairs_used"), "pairs of the checks: 11 stated"),
    ("size used", unlisted, total("alignment_size_used"), "size of the alignments: 25 stated"),
    ("over a form", unlisted, cell("forms", 1, "pairs", 7), "2 forms outside the budget of the c"),
    ("scope form", limited, cell("forms", 1, "limit_scope", "form"), "outside the budget of the c"),
    ("result early", limited, cell("forms", 2, "limit_scope", "result"), "outside the budget of"),
    ("scope of size", unlisted, cell("forms", 4, "not_listed", "form"), "budget of the alignme"),
    # The cases.
    ("case order", lifecycle, rows_of("cases", lambda rows: rows.reverse()), "out of byte order"),
    ("another form", lifecycle, cell("cases", 0, "form_number", 4), "2 forms whose cases differ"),
    ("forms exchanged", alike, forms_exchanged(0, 1), "2 cases whose steps are not those of"),
    ("form of no step", alike, forms_exchanged(0, 2), "2 cases whose steps are not those of"),
    ("copy", lifecycle, cell("cases", 0, "verdict", "deviating"), "1 cases whose verdict, reason"),
    ("copied mark", lifecycle, cell("cases", 5, "may_be_incomplete", False), "is not their form"),
    ("copied scope", limited, cell("cases", 0, "limit_scope", "result"), "is not their form's"),
    # The deviations.
    ("a row lost", lifecycle, rows_of("deviations", lambda rows: rows.slice(1)), "as their cost"),
    ("row order", lifecycle, rows_of("deviations", lambda rows: rows.reverse()), "of their order"),
    ("place", lifecycle, cell("deviations", 0, "place", 3), "that differ from the alignment"),
    ("kind", lifecycle, cell("deviations", 0, "kind", "extra"), "extra steps that are no step"),
    ("named", lifecycle, cell("deviations", 0, "activity_number", 1), "differ from the alignment"),
    ("another case", lifecycle, cell("deviations", 3, "event", 2), "1 extra steps that are no st"),
    ("another step", lifecycle, cell("deviations", 3, "event", 25), "1 deviations that differ"),
    ("before", lifecycle, cell("deviations", 0, "before_event", 13), "1 deviations that differ"),
    ("after", lifecycle, cell("deviations", 0, "after_event", None), "1 deviations that differ"),
    # The totals.
    ("conforming", lifecycle, total("conforming"), "cases conforming: 4 stated"),
    ("deviating", lifecycle, total("deviating"), "cases deviating: 4 stated"),
    ("marked", lifecycle, total("deviating_may_be_incomplete"), "maybe incomplete: 2 stated"),
    ("order", lifecycle, total("undetermined_order"), "cases undetermined for the order: 1"),
    ("limit form", limited, total("undetermined_limit_form"), "cases undetermined for the limit"),
    ("limit result", limited, total("undetermined_limit_result"), "the limit of the result: 3"),
    ("undecided", lifecycle, total("undetermined_order"), "cases with a verdict: 6 stated"),
    ("forms conforming", lifecycle, total("forms_conforming"), "forms conforming: 2 stated"),
    ("forms deviating", lifecycle, total("forms_deviating"), "forms deviating: 4 stated"),
    ("marked forms", lifecycle, total("forms_deviating_may_be_incomplete"), "forms deviating and"),
    ("order forms", lifecycle, total("forms_undetermined_order"), "forms undetermined for the or"),
    ("limit forms", limited, total("forms_undetermined_limit_form"), "forms undetermined for the"),
    ("result forms", limited, total("forms_undetermined_limit_result"), "forms undetermined for"),
    ("not listed cases", limited, total("not_listed_form"), "cases not listed for the limit of"),
    ("left out", unlisted, total("not_listed_result"), "cases not listed for the limit of the r"),
    ("not listed forms", limited, total("forms_not_listed_form"), "forms not listed for the limi"),
    ("forms left out", unlisted, total("forms_not_listed_result"), "forms not listed for the lim"),
    ("aligned cases", lifecycle, total("aligned_cases"), "cases of alignment fitness: 7 stated"),
    ("cost of all", lifecycle, total("alignment_cost"), "cost of all alignments: 5 stated"),
    ("worst cost", lifecycle, total("alignment_worst"), "worst cost of all alignments: 35 stat"),
]


@pytest.mark.parametrize(
    ("base", "corrupt", "line"),
    [corruption[1:] for corruption in CORRUPTIONS],
    ids=[corruption[0] for corruption in CORRUPTIONS],
)
def test_each_invariant_fails_on_a_corrupted_result(
    base: Callable[[], tuple[Result, Model]], corrupt: Corrupt, line: str
) -> None:
    result, model = base()
    assert violations(result, model) == []

    found = violations(corrupt(result), model)

    assert any(line in problem for problem in found), found


@pytest.mark.parametrize("other", [1, 2])
def test_only_its_steps_tell_that_a_case_has_another_form(other: int) -> None:
    result, model = alike()

    # Every other invariant holds: the counts, the copied columns and the figures agree.
    assert violations(forms_exchanged(0, other)(result), model) == [
        "2 cases whose steps are not those of their form"
    ]


def test_an_extra_step_named_twice_is_found() -> None:
    # A, B, B, B: the second and the third B are extra, records 3 and 4.
    model = sequence_of("A B")
    result = checked(written("C1", "A", "B", "B", "B"), model)

    found = violations(cell("deviations", 1, "event", 3)(result), model)

    assert "1 extra steps named twice" in found


def test_a_result_is_held_against_the_counts_of_its_dataset() -> None:
    result, model = lifecycle()

    assert violations(result, model, events=27, cases=7) == []
    assert violations(result, model, events=28, cases=7) == [
        "events of the dataset: 27 stated, 28 counted"
    ]
    assert violations(result, model, events=27, cases=8) == [
        "cases of the dataset: 7 stated, 8 counted"
    ]


def test_a_violation_never_names_an_activity_or_a_case() -> None:
    model = sequence_of("Secret-A Secret-B")
    result = checked(written("Case-7", "Secret-A", "Secret-B Secret-C"), model)
    broken = both(
        cell("cases", 0, "verdict", None),
        cell("forms", 0, "steps", [2, 1, 3]),
        cell("activities", 0, "steps", 7),
        total("steps"),
    )(result)

    found = violations(broken, model)

    assert len(found) >= 4
    assert not any("Secret" in line or "Case-7" in line for line in found)
