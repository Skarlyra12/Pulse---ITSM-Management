"""The conformance reference against the hand-worked fixtures and ADR-0045 (Phase 06, T5).

Every expected value comes from a fixture of T2 or is typed here from the text of ADR-0044 and
ADR-0045. The reference has no budgets, so of a fixture's runs those in which no budget left
anything out are compared.
"""

import json
from fractions import Fraction
from itertools import product
from pathlib import Path
from typing import Any

import pytest
from conformance_reference import (
    EXTRA,
    KINDS,
    MISSING,
    SYNCHRONOUS,
    Alignment,
    Form,
    Model,
    TooLargeError,
    admissible_orders,
    align,
    check_form,
    check_log,
    distance,
    read_log,
    verdict,
)

FIXTURES = Path(__file__).parents[4] / "datasets" / "synthetic" / "conformance-fixtures"
EXPECTED: dict[str, dict[str, Any]] = {
    path.parent.name: json.loads(path.read_text(encoding="utf-8"))
    for path in sorted(FIXTURES.glob("*/expected.json"))
}
ACCEPTED = [name for name, expected in EXPECTED.items() if "model" in expected]
LOGS = [name for name, expected in EXPECTED.items() if "runs" in expected]
_LIMIT_EFFECTS = (
    "undetermined_limit_form",
    "undetermined_limit_result",
    "not_listed_form",
    "not_listed_result",
)


def _complete_runs(name: str) -> list[dict[str, Any]]:
    """The runs of a log fixture that are written out whole and that no budget cut."""
    return [
        run
        for run in EXPECTED[name]["runs"]
        if "forms" in run and not any(run["result"][member] for member in _LIMIT_EFFECTS)
    ]


RUNS = [(name, place) for name in LOGS for place in range(len(_complete_runs(name)))]


def _model(name: str) -> Model:
    return Model((FIXTURES / name / "model.json").read_bytes())


def test_the_fixtures_are_all_here() -> None:
    """92 folders: 15 logs and 77 documents only, 11 of which are accepted."""
    assert len(EXPECTED) == 92
    assert len(LOGS) == 15
    assert len(ACCEPTED) == 15 + 11
    assert all(_complete_runs(name) for name in LOGS)


# --- models ------------------------------------------------------------------------------------


@pytest.mark.parametrize("name", ACCEPTED)
def test_states_and_shortest_run_of_every_accepted_model(name: str) -> None:
    expected = EXPECTED[name]["model"]
    model = _model(name)

    assert model.states == expected["states"]
    assert model.shortest_run == expected["shortest_run"]
    assert len(model.activities) == expected["activities"]

    # Some fixtures write short letters for their activities ("letters" in their README).
    letters = expected.get("letters", {})

    def written_out(sequence: list[str]) -> tuple[str, ...]:
        return tuple(letters.get(word, word) for word in sequence)

    if "state_list" in expected:
        reached = [
            model.state_after(written_out(state["beginning"])) for state in expected["state_list"]
        ]
        assert None not in reached
        assert len(set(reached)) == len(reached) == expected["states"]
        for state, found in zip(expected["state_list"], reached, strict=True):
            assert found is not None
            assert model.may_end(found) == state["may_end"]
    if "a_shortest_run" in expected:
        run = written_out(expected["a_shortest_run"])
        assert len(run) == model.shortest_run
        assert run in model.runs(len(run))
    if model.shortest_run:
        assert not model.runs(model.shortest_run - 1)


@pytest.mark.parametrize("name", LOGS)
def test_listed_runs_and_automaton_agree(name: str) -> None:
    """Two methods of one reference: what is listed is exactly what the automaton reads."""
    model = _model(name)
    if len(model.activities) > 8:
        pytest.skip("too many sequences to try one by one")
    longest = 5
    alphabet = sorted(model.activities)
    accepted = set()
    beginnings = set()
    for length in range(longest + 1):
        for sequence in product(alphabet, repeat=length):
            state = model.state_after(sequence)
            if state is None:
                assert not model.is_beginning(sequence)
                continue
            beginnings.add(sequence)
            if model.may_end(state):
                accepted.add(sequence)
    assert accepted == model.runs(longest)
    assert all(model.is_beginning(sequence) for sequence in beginnings)


# --- logs --------------------------------------------------------------------------------------


def _names(run: dict[str, Any]) -> dict[int, str]:
    return {row["number"]: row["activity"] for row in run["activities"]}


def _form(row: dict[str, Any], names: dict[int, str]) -> Form:
    form, start = [], 0
    for size in row["instants"]:
        steps = [names[number] for number in row["steps"][start : start + size]]
        form.append(tuple(sorted(steps, key=str.encode)))
        start += size
    return tuple(form)


def _alignment(row: dict[str, Any], names: dict[int, str]) -> Alignment | None:
    if row["move_kinds"] is None:
        return None
    return tuple(
        (KINDS[kind], names[number])
        for kind, number in zip(row["move_kinds"], row["move_activities"], strict=True)
    )


def _deviation_rows(rows: list[dict[str, Any]], names: dict[int, str]) -> list[tuple[Any, ...]]:
    return sorted(
        (
            row["case_id"],
            row["place"],
            row["kind"],
            names[row["activity_number"]],
            row["event"],
            row["before_event"],
            row["after_event"],
        )
        for row in rows
    )


def _compare(name: str, run: dict[str, Any], events_file: str, named: list[Any]) -> None:
    model = _model(name)
    cases = read_log(FIXTURES / name / events_file)
    got = check_log(model, cases)
    names = _names(run)
    forms = {row["number"]: row for row in run["forms"]}
    forms_read = {case.case_id: case.form for case in cases}

    assert sorted(got.cases) == sorted(row["case_id"] for row in run["cases"])
    for row in run["cases"]:
        case_id = row["case_id"]
        result = got.cases[case_id]
        if row["form_number"] is None:
            assert result is None, case_id
            assert forms_read[case_id] == (), case_id
            continue
        assert result is not None, case_id
        form = forms[row["form_number"]]
        assert forms_read[case_id] == _form(form, names), case_id
        assert result.verdict == row["verdict"], case_id
        assert result.reason == row["reason"], case_id
        assert result.may_be_incomplete == row["may_be_incomplete"], case_id
        assert result.cost == form["cost"], case_id
        assert result.alignment == _alignment(form, names), case_id

    expected = run["result"]
    for member in (
        "conforming",
        "deviating",
        "deviating_may_be_incomplete",
        "undetermined_order",
        "cases_without_steps",
        "aligned_cases",
        "alignment_cost",
        "alignment_worst",
    ):
        assert getattr(got, member) == expected[member], member
    assert model.shortest_run == expected["shortest_run"]

    decided = expected["conforming"] + expected["deviating"]
    assert got.case_fitness == (Fraction(expected["conforming"], decided) if decided else None)
    worst = expected["alignment_worst"]
    assert got.alignment_fitness == (
        1 - Fraction(expected["alignment_cost"], worst) if worst else None
    )

    assert sorted(
        (
            d.case_id,
            d.place,
            d.kind,
            d.activity,
            d.event,
            d.before_event,
            d.after_event,
        )
        for d in got.deviations
    ) == _deviation_rows(named, names)


@pytest.mark.parametrize(("name", "place"), RUNS, ids=[f"{n}-{p}" for n, p in RUNS])
def test_every_log_fixture(name: str, place: int) -> None:
    run = _complete_runs(name)[place]
    _compare(name, run, run["events_file"], run["deviations"])


def test_the_log_written_in_another_order() -> None:
    """The same verdicts and alignments; the deviations may name other records."""
    name = "same-instant-rewritten"
    rewritten = EXPECTED[name]["rewritten"]
    _compare(name, EXPECTED[name]["runs"][0], rewritten["events_file"], rewritten["deviations"])


# --- the worked examples of ADR-0045, typed from the record -----------------------------------


def _activity(name: str) -> dict[str, Any]:
    return {"activity": name}


def _inline(block: dict[str, Any]) -> Model:
    return Model(json.dumps({"model": block}))


ITSM = _inline(
    {
        "sequence": [
            _activity("Register incident"),
            _activity("Categorise"),
            _activity("Assign to group"),
            {"optional": {"repeat": _activity("Reassign")}},
            {"optional": _activity("Escalate")},
            _activity("Resolve"),
            {"optional": {"sequence": [_activity("Reopen"), _activity("Resolve")]}},
            _activity("Close"),
        ]
    }
)
ONBOARDING = _inline(
    {
        "sequence": [
            _activity("Sign contract"),
            _activity("Create employee record"),
            {
                "parallel": [
                    {
                        "sequence": [
                            _activity("Create accounts"),
                            {"repeat": _activity("Grant access rights")},
                        ]
                    },
                    _activity("Prepare workplace"),
                    {"sequence": [_activity("Order equipment"), _activity("Deliver equipment")]},
                ]
            },
            _activity("First working day"),
        ]
    }
)


def _steps(*names: str) -> Form:
    return tuple((name,) for name in names)


def _moves(kind: str, *names: str) -> Alignment:
    return tuple((kind, name) for name in names)


def test_the_three_scenario_figures_of_the_record() -> None:
    """ADR-0044 gives 9 states and shortest run 5 for the ITSM model."""
    assert (ITSM.states, ITSM.shortest_run) == (9, 5)


def test_example_1_a_second_resolve_is_extra() -> None:
    form = _steps(
        "Register incident", "Categorise", "Assign to group", "Resolve", "Resolve", "Close"
    )
    got = check_form(ITSM, form)
    assert (got.verdict, got.may_be_incomplete, got.cost) == ("deviating", False, 1)
    assert got.alignment == (
        *_moves(SYNCHRONOUS, "Register incident", "Categorise", "Assign to group", "Resolve"),
        (EXTRA, "Resolve"),
        (SYNCHRONOUS, "Close"),
    )


def test_example_2_a_missing_close_whatever_was_written_first() -> None:
    form = (("Categorise", "Register incident"), ("Assign to group",), ("Resolve",))
    got = check_form(ITSM, form)
    assert (got.verdict, got.may_be_incomplete, got.cost) == ("deviating", True, 1)
    assert got.alignment == (
        *_moves(SYNCHRONOUS, "Register incident", "Categorise", "Assign to group", "Resolve"),
        (MISSING, "Close"),
    )


def test_example_3_prepare_workplace_is_placed_as_late_as_allowed() -> None:
    before = (
        "Sign contract",
        "Create employee record",
        "Create accounts",
        "Grant access rights",
        "Order equipment",
        "Deliver equipment",
    )
    got = check_form(ONBOARDING, _steps(*before, "First working day"))
    assert (got.verdict, got.may_be_incomplete, got.cost) == ("deviating", False, 1)
    assert got.alignment == (
        *_moves(SYNCHRONOUS, *before),
        (MISSING, "Prepare workplace"),
        (SYNCHRONOUS, "First working day"),
    )


def test_example_4_the_shorter_branch_costs_less() -> None:
    model = _inline(
        {
            "sequence": [
                _activity("A"),
                {
                    "choice": [
                        {"sequence": [_activity(n) for n in "BCDE"]},
                        _activity("F"),
                    ]
                },
            ]
        }
    )
    got = check_form(model, _steps("A", "B"))
    assert (got.verdict, got.may_be_incomplete, got.cost) == ("deviating", True, 2)
    assert got.alignment == ((SYNCHRONOUS, "A"), (EXTRA, "B"), (MISSING, "F"))


def test_example_5_a_second_a_in_parallel() -> None:
    model = _inline({"parallel": [_activity(n) for n in "ABC"]})
    got = check_form(model, (("A", "B"), ("A",)))
    assert (got.verdict, got.may_be_incomplete, got.cost) == ("deviating", False, 2)
    assert got.alignment == (
        (SYNCHRONOUS, "A"),
        (SYNCHRONOUS, "B"),
        (EXTRA, "A"),
        (MISSING, "C"),
    )


# --- small cases worked by hand, and the refusals ----------------------------------------------


def test_runs_of_each_block() -> None:
    repeated = _inline({"repeat": {"sequence": [_activity("A"), _activity("B")]}})
    assert repeated.runs(5) == {("A", "B"), ("A", "B", "A", "B")}
    side_by_side = _inline(
        {"parallel": [{"sequence": [_activity("A"), _activity("B")]}, _activity("C")]}
    )
    assert side_by_side.runs(3) == {("A", "B", "C"), ("A", "C", "B"), ("C", "A", "B")}
    either = _inline({"choice": [_activity("A"), {"optional": _activity("B")}]})
    assert either.runs(2) == {(), ("A",), ("B",)}


def test_orders_keep_instants_and_count_equal_steps_once() -> None:
    assert admissible_orders((("A", "A", "B"), ("C",))) == [
        ("A", "A", "B", "C"),
        ("A", "B", "A", "C"),
        ("B", "A", "A", "C"),
    ]


def test_cost_counts_insertions_and_deletions_only() -> None:
    assert distance(("A", "B", "C"), ("A", "X", "C")) == 2
    assert distance((), ("A", "B")) == 2


def test_some_order_fits_gives_undetermined() -> None:
    model = _inline({"sequence": [_activity("A"), _activity("B")]})
    assert verdict(model, (("A", "B"),)) == ("undetermined", "order")


def test_a_cost_beyond_the_shortest_run_looks_at_longer_runs() -> None:
    """One or more A, or one B: the shortest run has one step, and five A are a run."""
    model = _inline({"choice": [{"repeat": _activity("A")}, _activity("B")]})
    cost, alignment = align(model, _steps("X", "A", "A", "A", "A", "A"))
    assert cost == 1
    assert alignment == ((EXTRA, "X"), *_moves(SYNCHRONOUS, "A", "A", "A", "A", "A"))


def test_too_many_orders_are_refused() -> None:
    names = tuple(f"secret-{n}" for n in range(8))  # 8! = 40,320 orders
    with pytest.raises(TooLargeError) as refused:
        admissible_orders((names,))
    assert "secret" not in str(refused.value)


def test_too_many_runs_are_refused() -> None:
    model = _inline({"parallel": [_activity(f"secret-{n}") for n in range(12)]})
    with pytest.raises(TooLargeError) as refused:
        model.runs(12)
    assert "secret" not in str(refused.value)
