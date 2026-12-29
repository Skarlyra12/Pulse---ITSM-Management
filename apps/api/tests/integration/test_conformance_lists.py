"""The lists behind a conformance result, over the API against real PostgreSQL (ADR-0046).

Expected values come from the hand fixtures in ``datasets/synthetic/conformance-fixtures``, from
the hand verdicts of the noisy logs and from the stored totals of a result, never from the list
that is tested.
"""

import json
import uuid
from collections import Counter
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import Engine, event, text
from sqlalchemy.orm import Session
from test_conformance import (
    _POPULATIONS_LOG,
    CHECKS,
    OF_MODEL,
    SECRET_ACTIVITY,
    SECRET_CASE,
    Env,
    Import,
    _compare_recorded,
    checked,
    environment,
    expected_rows,
    import_model,
    imported_log,
    log_fixtures,
    reference,
    under_budgets,
)
from test_conformance_models import FIXTURES, PROBLEM, document
from test_discovery import (  # noqa: F401  # fixtures and helpers shared with discovery
    MAPPING,
    SYNTHETIC,
    import_dataset,
)

from pulse.config import Mode, Settings
from pulse.main import create_app
from pulse.modules.conformance import identity, pipeline, service
from pulse.pagination import cursor_scope, encode_cursor

pytestmark = pytest.mark.integration

RESULT = "/api/v1/conformance-results/{result_id}"
ACTIVITIES = RESULT + "/activities"
FORMS = RESULT + "/forms"
FORM = FORMS + "/{number}"
STEPS = FORM + "/steps"
ALIGNMENT = FORM + "/alignment"
CASES = RESULT + "/cases"
DEVIATIONS = RESULT + "/deviations"

# Small enough that every budget leaves forms out of the noisy ITSM log.
SMALL = {
    "check": {"per_form": 6, "per_result": 40},
    "alignment": {"per_form": 120, "per_result": 600},
}
# Both scopes leave deviating forms without an alignment: a size is nine states times the points.
BOTH_SCOPES = {
    "check": {"per_form": 100_000, "per_result": 10_000_000},
    "alignment": {"per_form": 60, "per_result": 150},
}
MOVE_KINDS = {0: "synchronous", 1: "extra", 2: "missing"}


@pytest.fixture
def env(ingestion_settings: Settings, sync_engine: Engine) -> Iterator[Env]:
    with environment(ingestion_settings, sync_engine) as found:
        yield found


# --- reading a list to its last page ----------------------------------------------------------


@dataclass
class Lists:
    """The reads of one result. A list is read to its last page."""

    env: Env
    result_id: str

    def get(self, template: str, number: int | None = None, **params: Any) -> Any:
        path = template.replace("{result_id}", self.result_id).replace("{number}", str(number))
        return self.env.api.call("GET", template, path, params=params)

    def one(self, template: str, number: int | None = None, **params: Any) -> dict[str, Any]:
        response = self.get(template, number, **params)
        assert response.status_code == 200, response.text
        answer: dict[str, Any] = response.json()
        return answer

    def all(
        self, template: str, number: int | None = None, *, size: int = 100, **params: Any
    ) -> list[dict[str, Any]]:
        items: list[dict[str, Any]] = []
        params["limit"] = size
        while True:
            page = self.one(template, number, **params)
            items += page["items"]
            assert len(page["items"]) <= size
            if page["next_cursor"] is None:
                return items
            assert len(page["items"]) == size  # only the last page is short
            params["cursor"] = page["next_cursor"]


def checked_under(
    env: Env, dataset: uuid.UUID, model_id: str, budgets: dict[str, dict[str, int]] | None
) -> dict[str, Any]:
    if budgets is None:
        return checked(env, dataset, model_id)
    with environment(under_budgets(env.settings, budgets), env.engine) as other:
        return checked(other, dataset, model_id)


def noisy(
    env: Env,
    import_dataset: Import,  # noqa: F811
    folder: str = "itsm-noisy",
    budgets: dict[str, dict[str, int]] | None = None,
) -> tuple[Lists, dict[str, Any]]:
    truth = json.loads((SYNTHETIC / folder / "conformance-truth.json").read_text())
    dataset = imported_log(import_dataset, folder)
    result = checked_under(env, dataset, reference(env, truth["model"]), budgets)
    return Lists(env, result["id"]), result


def fixture_result(
    env: Env,
    import_dataset: Import,  # noqa: F811
    name: str,
    events: str = "events.csv",
) -> tuple[Lists, dict[str, Any]]:
    """The result of a hand fixture's log under its model and the default budgets."""
    folder = FIXTURES / name
    dataset = import_dataset(folder / events, f"{name}-{events}", MAPPING)
    result = checked(env, dataset, import_model(env, (folder / "model.json").read_bytes()))
    return Lists(env, result["id"]), result


# --- the hand fixtures, row for row -----------------------------------------------------------


def answers_of(expected: dict[str, Any]) -> dict[str, Any]:
    """What the lists answer for hand-computed rows."""
    names = {row["number"]: row["activity"] for row in expected["activities"]}
    forms: dict[int, dict[str, Any]] = {}
    steps: dict[int, list[dict[str, Any]]] = {}
    moves: dict[int, list[dict[str, Any]] | None] = {}
    members = [
        "number",
        "step_count",
        "instants",
        "cases",
        "order_dependent",
        "verdict",
        "reason",
        "limit_scope",
        "may_be_incomplete",
        "pairs",
        "cost",
        "not_listed",
    ]
    for form in expected["forms"]:
        number = form["number"]
        forms[number] = {name: form[name] for name in members}
        forms[number]["first_steps"] = [names[step] for step in form["steps"][:30]]
        instant_of = [
            instant for instant, size in enumerate(form["instants"], start=1) for _ in range(size)
        ]
        steps[number] = [
            {"place": place, "instant": instant, "activity": names[step]}
            for place, (step, instant) in enumerate(
                zip(form["steps"], instant_of, strict=True), start=1
            )
        ]
        moves[number] = None
        if form["cost"] is None:
            continue
        unread = iter(instant_of)
        moves[number] = [
            {
                "place": place,
                "kind": MOVE_KINDS[kind],
                "activity": names[activity],
                "instant": None if kind == 2 else next(unread),
            }
            for place, (kind, activity) in enumerate(
                zip(form["move_kinds"], form["move_activities"], strict=True), start=1
            )
        ]

    ref = ("number", "step_count", "instants", "first_steps", "cases")
    cases = []
    for case in expected["cases"]:
        of = forms.get(case["form_number"])
        cases.append(
            {
                "case_id": case["case_id"],
                "form": None if of is None else {name: of[name] for name in ref},
                "verdict": case["verdict"],
                "reason": case["reason"],
                "limit_scope": case["limit_scope"],
                "may_be_incomplete": case["may_be_incomplete"],
                "cost": None if of is None else of["cost"],
                "not_listed": None if of is None else of["not_listed"],
                "other_events": case["other_events"],
            }
        )
    deviations: dict[str, list[dict[str, Any]]] = {case["case_id"]: [] for case in cases}
    for row in expected["deviations"]:
        deviations[row["case_id"]].append(
            {
                "place": row["place"],
                "kind": row["kind"],
                "activity": names[row["activity_number"]],
                "record": row["event"],
                "before_record": row["before_event"],
                "after_record": row["after_event"],
            }
        )
    return {
        "activities": expected["activities"],
        "forms": sorted(forms.values(), key=lambda form: (-form["cases"], form["number"])),
        "steps": steps,
        "moves": moves,
        "cases": cases,
        "deviations": deviations,
    }


@pytest.mark.parametrize("name", log_fixtures())
def test_every_list_of_a_fixture_is_what_was_computed_by_hand(
    name: str,
    env: Env,
    import_dataset: Import,  # noqa: F811
) -> None:
    folder = FIXTURES / name
    runs = json.loads((folder / "expected.json").read_text())["runs"]
    datasets: dict[str, uuid.UUID] = {}

    for wanted in runs:
        events = wanted["events_file"]
        if events not in datasets:
            datasets[events] = import_dataset(folder / events, f"{name}-{events}", MAPPING)
        model = import_model(env, (folder / "model.json").read_bytes())
        result = checked_under(env, datasets[events], model, wanted["budgets"])
        lists = Lists(env, result["id"])
        expected = answers_of(expected_rows(runs, wanted))

        assert lists.all(ACTIVITIES, size=2) == expected["activities"]
        assert lists.all(FORMS, size=2) == expected["forms"]
        for form in expected["forms"]:
            number = form["number"]
            assert lists.one(FORM, number) == form
            assert lists.all(STEPS, number, size=2) == expected["steps"][number]
            if expected["moves"][number] is None:
                response = lists.get(ALIGNMENT, number)
                assert response.status_code == 404, response.text
                assert response.json()["type"] == f"{PROBLEM}alignment-not-available"
            else:
                assert lists.all(ALIGNMENT, number, size=2) == expected["moves"][number]
        assert lists.all(CASES, size=2) == expected["cases"]
        for case_id, rows in expected["deviations"].items():
            assert lists.all(DEVIATIONS, size=1, case_id=case_id) == rows, case_id


# --- AC-1: the hand verdicts, through the API -------------------------------------------------


@pytest.mark.parametrize("folder", ["itsm-noisy", "o2c-noisy", "onboarding-noisy"])
def test_the_listed_cases_of_a_noisy_log_are_those_of_its_hand_verdicts(
    folder: str,
    env: Env,
    import_dataset: Import,  # noqa: F811
) -> None:
    truth = json.loads((SYNTHETIC / folder / "conformance-truth.json").read_text())
    deviating = {
        (case["case_id"], case["may_be_incomplete"])
        for case in truth["cases"]
        if case["verdict"] == "deviating"
    }
    undetermined = {
        (case["case_id"], case["reason"])
        for case in truth["cases"]
        if case["verdict"] == "undetermined"
    }
    lists, result = noisy(env, import_dataset, folder)
    everyone = {case["case_id"] for case in lists.all(CASES)}

    found = lists.all(CASES, verdict="deviating")
    assert {(case["case_id"], case["may_be_incomplete"]) for case in found} == deviating
    found = lists.all(CASES, verdict="undetermined")
    assert {(case["case_id"], case["reason"]) for case in found} == undetermined
    assert {reason for _, reason in undetermined} <= {"order"}
    others = {case_id for case_id, _ in deviating | undetermined}
    conforming = lists.all(CASES, verdict="conforming")
    assert {case["case_id"] for case in conforming} == everyone - others
    assert len(everyone) == result["cases"]

    # Every case has a step, none is stopped by a limit, and no deviating form is unlisted.
    assert lists.all(CASES, verdict="without_steps") == []
    assert lists.all(CASES, reason="limit") == []
    for scope in ("form", "result"):
        assert lists.all(CASES, not_listed=scope) == []
        assert lists.all(FORMS, not_listed=scope) == []


# --- AC-4, second half: another written order of same-instant events --------------------------


def test_another_order_of_same_instant_events_changes_only_the_records_and_the_checksum(
    env: Env,
    import_dataset: Import,  # noqa: F811
) -> None:
    first, one = fixture_result(env, import_dataset, "same-instant-rewritten")
    second, other = fixture_result(
        env, import_dataset, "same-instant-rewritten", "events-rewritten.csv"
    )

    of_the_file = ("id", "dataset_id", "created_at", "dataset_fingerprint", "checksum")
    assert {k: v for k, v in one.items() if k not in of_the_file} == {
        k: v for k, v in other.items() if k not in of_the_file
    }
    assert one["checksum"] != other["checksum"]
    for template in (ACTIVITIES, FORMS, CASES):
        assert first.all(template) == second.all(template), template
    for form in first.all(FORMS):
        number = form["number"]
        assert first.all(STEPS, number) == second.all(STEPS, number)
        assert first.all(ALIGNMENT, number) == second.all(ALIGNMENT, number)

    records = ("record", "before_record", "after_record")
    named: dict[str, list[list[tuple[Any, ...]]]] = {}
    for case_id in ("J1", "J2", "J3"):
        rows = [lists.all(DEVIATIONS, case_id=case_id) for lists in (first, second)]
        same = [[{k: v for k, v in row.items() if k not in records} for row in of] for of in rows]
        assert same[0] == same[1]
        named[case_id] = [[tuple(row[name] for name in records) for row in of] for of in rows]
    # As the fixture's README works them out: in the file, then in the rewritten file.
    assert named == {
        "J1": [[(None, 4, None)], [(None, 3, None)]],
        "J2": [[(9, None, None)], [(8, None, None)]],
        "J3": [[(16, None, None), (15, None, None)], [(16, None, None), (14, None, None)]],
    }


# --- AC-5: every number of a result is the length of a list -----------------------------------


def selections(result: dict[str, Any]) -> list[tuple[dict[str, Any], dict[str, int]]]:
    """The parameters that open each count of cases and forms, with the stored counts."""
    verdicts, budgets = result["verdicts"], result["budgets"]
    deviating, undetermined = verdicts["deviating"], verdicts["undetermined"]
    every = {"cases": result["cases"], "forms": result["forms"]}
    incomplete = deviating["may_be_incomplete"]
    cannot = deviating["cannot_be_completed"]
    return [
        ({}, every),
        ({"verdict": "conforming"}, verdicts["conforming"]),
        ({"verdict": "deviating"}, deviating),
        ({"verdict": "deviating", "may_be_incomplete": True}, incomplete),
        ({"verdict": "deviating", "may_be_incomplete": False}, cannot),
        ({"may_be_incomplete": True}, incomplete),
        ({"may_be_incomplete": False}, cannot),
        ({"verdict": "undetermined"}, undetermined),
        ({"reason": "order"}, undetermined["order"]),
        ({"verdict": "undetermined", "reason": "order"}, undetermined["order"]),
        ({"reason": "limit", "limit_scope": "form"}, undetermined["limit_form"]),
        ({"reason": "limit", "limit_scope": "result"}, undetermined["limit_result"]),
        ({"limit_scope": "form"}, budgets["check"]["left_out_form"]),
        ({"limit_scope": "result"}, budgets["check"]["left_out_result"]),
        ({"not_listed": "form"}, budgets["alignment"]["left_out_form"]),
        (
            {"verdict": "deviating", "not_listed": "result"},
            budgets["alignment"]["left_out_result"],
        ),
    ]


def records_are_of_the_case(
    env: Env, dataset_id: str, case_id: str, deviations: list[dict[str, Any]]
) -> None:
    """Every deviation names a record of its case, and an extra step one with its activity."""
    response = env.api.client.get(
        f"/api/v1/datasets/{dataset_id}/events", params={"case_id": case_id, "limit": 200}
    )
    assert response.status_code == 200, response.text
    page = response.json()
    assert page["next_cursor"] is None
    events = {event["source_sequence"]: event for event in page["items"]}
    for row in deviations:
        if row["kind"] == "extra":
            assert events[row["record"]]["activity"] == row["activity"]
            assert events[row["record"]]["lifecycle"] in (None, "complete")
            assert (row["before_record"], row["after_record"]) == (None, None)
        else:
            assert row["record"] is None
            for name in ("before_record", "after_record"):
                assert row[name] is None or row[name] in events


def every_number(lists: Lists, result: dict[str, Any]) -> None:
    """Read every list to its last page and hold its length against the stored member."""
    for params, wanted in selections(result):
        assert len(lists.all(CASES, size=7, **params)) == wanted["cases"], params
        forms = lists.all(FORMS, size=3, **params)
        assert len(forms) == wanted["forms"], params
        assert forms == sorted(forms, key=lambda form: (-form["cases"], form["number"]))

    cases = lists.all(CASES)
    assert [case["case_id"] for case in cases] == sorted({case["case_id"] for case in cases})
    without = lists.all(CASES, verdict="without_steps")
    assert len(without) == result["cases_without_steps"]
    assert all(case["form"] is None and case["verdict"] is None for case in without)
    others = lists.all(CASES, with_other_events=True)
    assert len(others) == result["cases_with_other_events"]
    assert len(lists.all(CASES, with_other_events=False)) == result["cases"] - len(others)

    fitness = result["alignment_fitness"]
    assert sum(case["cost"] or 0 for case in cases) == fitness["cost"]
    unlisted = sum(len(lists.all(CASES, not_listed=scope)) for scope in ("form", "result"))
    assert unlisted == fitness["left_out"]["not_listed"]
    decided = result["case_fitness"]["decided"]
    assert fitness["cases"] == decided - unlisted

    activities = lists.all(ACTIVITIES, size=3)
    assert len(activities) == result["activities"]
    assert len(lists.all(ACTIVITIES, in_model=False)) == result["activities_not_in_model"]
    assert len(lists.all(ACTIVITIES, in_log=False)) == result["activities_not_in_log"]
    assert lists.all(ACTIVITIES, in_model=True) == [a for a in activities if a["in_model"]]
    assert lists.all(ACTIVITIES, in_log=True) == [a for a in activities if a["steps"]]
    named = [a for a in activities if a["extra"] + a["missing"]]
    assert lists.all(ACTIVITIES, deviating=True) == named
    assert lists.all(ACTIVITIES, deviating=False) == [a for a in activities if a not in named]

    for form in lists.all(FORMS):
        number = form["number"]
        assert lists.one(FORM, number) == form
        of_form = lists.all(CASES, form=number)
        assert len(of_form) == form["cases"]
        assert {case["cost"] for case in of_form} == {form["cost"]}
        steps = lists.all(STEPS, number, size=4)
        assert [step["place"] for step in steps] == list(range(1, form["step_count"] + 1))
        sizes = Counter(step["instant"] for step in steps)
        assert [sizes[instant] for instant in sorted(sizes)] == form["instants"]
        assert [step["activity"] for step in steps[:30]] == form["first_steps"]
        if form["cost"] is None:
            response = lists.get(ALIGNMENT, number)
            assert response.status_code == 404, response.text
            assert response.json()["type"] == f"{PROBLEM}alignment-not-available"
            continue
        moves = lists.all(ALIGNMENT, number, size=4)
        assert [move["place"] for move in moves] == list(range(1, len(moves) + 1))
        assert sum(move["kind"] != "synchronous" for move in moves) == form["cost"]
        # The moves that read a step read the steps of each instant.
        read = Counter((m["instant"], m["activity"]) for m in moves if m["kind"] != "missing")
        assert read == Counter((step["instant"], step["activity"]) for step in steps)

    deviations = {
        case["case_id"]: lists.all(DEVIATIONS, size=1, case_id=case["case_id"]) for case in cases
    }
    for case in cases:
        assert len(deviations[case["case_id"]]) == (case["cost"] or 0)
        if case["cost"]:
            records_are_of_the_case(
                lists.env, result["dataset_id"], case["case_id"], deviations[case["case_id"]]
            )
    for activity in activities:
        for kind in ("extra", "missing"):
            found = lists.all(CASES, size=3, activity=activity["activity"], kind=kind)
            assert len(found) == activity[f"{kind}_cases"], (activity["number"], kind)
            rows = [
                row
                for case in found
                for row in deviations[case["case_id"]]
                if (row["activity"], row["kind"]) == (activity["activity"], kind)
            ]
            assert len(rows) == activity[kind]


def _noisy_default(env: Env, load: Import, tmp_path: Path) -> dict[str, Any]:
    return noisy(env, load)[1]


def _noisy_small(env: Env, load: Import, tmp_path: Path) -> dict[str, Any]:
    result = noisy(env, load, budgets=SMALL)[1]
    for scope in ("limit_form", "limit_result"):
        assert result["verdicts"]["undetermined"][scope]["forms"] > 0
    assert result["budgets"]["alignment"]["left_out_result"]["forms"] > 0
    return result


def _noisy_both_scopes(env: Env, load: Import, tmp_path: Path) -> dict[str, Any]:
    result = noisy(env, load, budgets=BOTH_SCOPES)[1]
    for scope in ("left_out_form", "left_out_result"):
        assert result["budgets"]["alignment"][scope]["forms"] > 0
    return result


def _populations(env: Env, load: Import, tmp_path: Path) -> dict[str, Any]:
    log = tmp_path / "events.csv"
    log.write_text(_POPULATIONS_LOG)
    model = import_model(
        env,
        document(
            {
                "sequence": [
                    {"activity": "Open"},
                    {"activity": "Work"},
                    {"optional": {"activity": "Escalate"}},
                    {"activity": "Close"},
                ]
            },
            "Open, work, close",
        ),
    )
    result = checked(env, load(log, "populations", MAPPING), model)
    assert result["cases_without_steps"] > 0
    assert result["cases_with_other_events"] > 0
    assert result["activities_not_in_model"] > 0
    assert result["activities_not_in_log"] > 0
    return result


@pytest.mark.parametrize(
    "make",
    [_noisy_default, _noisy_small, _noisy_both_scopes, _populations],
    ids=["noisy", "every budget reached", "both scopes unlisted", "every population"],
)
def test_every_number_of_a_result_is_the_length_of_its_list(
    make: Callable[[Env, Import, Path], dict[str, Any]],
    env: Env,
    import_dataset: Import,  # noqa: F811
    tmp_path: Path,
) -> None:
    result = make(env, import_dataset, tmp_path)

    every_number(Lists(env, result["id"]), result)


# --- the line of a stored result: the mark and the reasons are counted (ADR-0045) -------------


def stored_lines(env: Env, result: dict[str, Any]) -> list[dict[str, Any]]:
    """The one result of its dataset and of its model, as the two lists and its page answer it."""
    paths = (
        (CHECKS, CHECKS.format(dataset_id=result["dataset_id"])),
        (OF_MODEL, OF_MODEL.format(model_id=result["model"]["id"])),
    )
    listed = []
    for template, path in paths:
        response = env.api.call("GET", template, path)
        assert response.status_code == 200, response.text
        [summary] = response.json()["items"]
        listed.append(summary)
    return [*listed, result]


def test_the_line_of_a_result_counts_the_mark_and_the_reasons_as_its_lists_do(
    env: Env,
    import_dataset: Import,  # noqa: F811
) -> None:
    # Small budgets on the noisy log leave a case of every kind, and both scopes of a limit.
    lists, result = noisy(env, import_dataset, budgets=SMALL)
    incomplete = len(lists.all(CASES, verdict="deviating", may_be_incomplete=True))
    cannot = len(lists.all(CASES, verdict="deviating", may_be_incomplete=False))
    order = len(lists.all(CASES, reason="order"))
    limit = len(lists.all(CASES, reason="limit"))
    assert incomplete > 0
    assert cannot > 0
    assert order > 0
    assert lists.all(CASES, limit_scope="form")
    assert lists.all(CASES, limit_scope="result")

    for found in stored_lines(env, result):
        assert found["deviating_may_be_incomplete"] == incomplete
        assert found["deviating"] - found["deviating_may_be_incomplete"] == cannot
        assert found["undetermined_order"] == order
        assert found["undetermined_limit"] == limit

    deviating, undetermined = result["verdicts"]["deviating"], result["verdicts"]["undetermined"]
    assert result["deviating_may_be_incomplete"] == deviating["may_be_incomplete"]["cases"]
    assert result["undetermined_order"] == undetermined["order"]["cases"]
    assert result["undetermined_limit"] == (
        undetermined["limit_form"]["cases"] + undetermined["limit_result"]["cases"]
    )


def test_the_line_of_a_result_without_such_cases_counts_zero(
    env: Env,
    import_dataset: Import,  # noqa: F811
) -> None:
    dataset = imported_log(import_dataset, "o2c-small")
    result = checked(env, dataset, reference(env, "o2c.json"))
    lists = Lists(env, result["id"])
    assert lists.all(CASES, verdict="deviating") == lists.all(CASES, verdict="undetermined") == []

    for found in stored_lines(env, result):
        assert found["conforming"] == 100
        assert found["deviating_may_be_incomplete"] == 0
        assert found["undetermined_order"] == 0
        assert found["undetermined_limit"] == 0


def test_parameters_narrow_together_and_pages_keep_the_order(
    env: Env,
    import_dataset: Import,  # noqa: F811
) -> None:
    lists, _ = noisy(env, import_dataset)
    cases = lists.all(CASES, size=500)
    forms = lists.all(FORMS, size=100)

    found = lists.all(CASES, size=1, verdict="deviating", with_other_events=False)
    assert found == [case for case in cases if case["verdict"] == "deviating"]
    # No conforming case was stopped by a limit: the two parameters leave nothing.
    assert lists.all(CASES, verdict="conforming", limit_scope="form") == []
    number = next(f["number"] for f in forms if f["verdict"] == "deviating")
    of_form = [case for case in cases if case["form"]["number"] == number]
    assert lists.all(CASES, size=1, form=number, verdict="deviating") == of_form
    assert lists.all(CASES, form=number, verdict="conforming") == []
    for dependent in (True, False):
        assert lists.all(FORMS, size=1, order_dependent=dependent) == [
            form for form in forms if form["order_dependent"] is dependent
        ]

    activity = next(a["activity"] for a in lists.all(ACTIVITIES) if a["extra"])
    with_extra = lists.all(CASES, activity=activity, kind="extra")
    narrowed = lists.all(CASES, size=1, activity=activity, kind="extra", may_be_incomplete=False)
    assert narrowed == [case for case in with_extra if case["may_be_incomplete"] is False]

    whole = lists.all(ACTIVITIES)
    assert lists.all(ACTIVITIES, size=1) == whole
    assert lists.all(FORMS, size=1) == forms
    assert lists.all(CASES, size=1) == cases


# --- one case ---------------------------------------------------------------------------------


def test_a_case_is_read_by_its_id_and_an_unknown_one_is_an_empty_page(
    env: Env,
    import_dataset: Import,  # noqa: F811
) -> None:
    lists, _ = fixture_result(env, import_dataset, "same-instant-rewritten")

    one = lists.one(CASES, case_id="J2")
    assert [case["case_id"] for case in one["items"]] == ["J2"]
    assert one["next_cursor"] is None
    assert lists.one(CASES, case_id="J2", verdict="conforming")["items"] == []
    for unknown in ("J4", "j2", "", "J2' OR '1'='1", "Ünknown"):
        assert lists.one(CASES, case_id=unknown) == {"items": [], "next_cursor": None}
        assert lists.one(DEVIATIONS, case_id=unknown) == {"items": [], "next_cursor": None}


# --- what is refused --------------------------------------------------------------------------

_TOGETHER = "`activity` and `kind` are given together."
_OF_UNDETERMINED = (
    "`reason` belongs to the verdict `undetermined`: it cannot be combined with another."
)
_OF_DEVIATING = (
    "`may_be_incomplete` and `not_listed` belong to the verdict `deviating`: they cannot "
    "be combined with another."
)


@pytest.mark.parametrize(
    ("template", "params", "rule"),
    [
        (CASES, {"kind": "extra"}, _TOGETHER),
        (CASES, {"activity": "Close"}, _TOGETHER),
        (CASES, {"reason": "order", "verdict": "conforming"}, _OF_UNDETERMINED),
        (CASES, {"reason": "limit", "verdict": "deviating"}, _OF_UNDETERMINED),
        (CASES, {"reason": "order", "verdict": "without_steps"}, _OF_UNDETERMINED),
        (CASES, {"may_be_incomplete": True, "verdict": "conforming"}, _OF_DEVIATING),
        (CASES, {"may_be_incomplete": False, "verdict": "undetermined"}, _OF_DEVIATING),
        (CASES, {"not_listed": "form", "verdict": "without_steps"}, _OF_DEVIATING),
        (FORMS, {"reason": "order", "verdict": "conforming"}, _OF_UNDETERMINED),
        (FORMS, {"may_be_incomplete": True, "verdict": "undetermined"}, _OF_DEVIATING),
        (FORMS, {"not_listed": "result", "verdict": "conforming"}, _OF_DEVIATING),
    ],
)
def test_parameters_that_cannot_be_combined_are_refused_with_the_rule(
    template: str,
    params: dict[str, Any],
    rule: str,
    env: Env,
    import_dataset: Import,  # noqa: F811
) -> None:
    lists, _ = fixture_result(env, import_dataset, "same-instant-rewritten")

    response = lists.get(template, **params)

    assert response.status_code == 422, response.text
    problem = response.json()
    assert problem["type"] == f"{PROBLEM}invalid-conformance-request"
    assert problem["detail"] == rule
    assert "Close" not in response.text


def test_a_value_that_a_parameter_does_not_take_is_refused_without_quoting_it(
    env: Env,
    import_dataset: Import,  # noqa: F811
) -> None:
    lists, _ = fixture_result(env, import_dataset, "same-instant-rewritten")
    marker = "submitted-marker"
    refused: list[tuple[str, int | None, dict[str, Any]]] = [
        (CASES, None, {"verdict": marker}),
        (CASES, None, {"reason": marker}),
        (CASES, None, {"limit_scope": marker}),
        (CASES, None, {"not_listed": marker}),
        (CASES, None, {"kind": marker, "activity": "Close"}),
        (CASES, None, {"form": 0}),
        (CASES, None, {"form": 2**31}),
        (CASES, None, {"case_id": f"{marker}\x00"}),
        (CASES, None, {"case_id": marker * 300}),
        (CASES, None, {"activity": f"{marker}\x00", "kind": "extra"}),
        (CASES, None, {"limit": 501}),
        (DEVIATIONS, None, {}),
        (DEVIATIONS, None, {"case_id": f"{marker}\x00"}),
        (FORMS, None, {"verdict": "without_steps"}),
        (FORMS, None, {"limit": 101}),
        (FORM, 0, {}),
        (STEPS, 2**31, {}),
        (ACTIVITIES, None, {"deviating": marker}),
    ]

    for template, number, params in refused:
        response = lists.get(template, number, **params)
        assert response.status_code == 422, (template, params, response.text)
        assert marker not in response.text


def test_an_activity_that_the_result_does_not_have_is_refused_by_number(
    env: Env,
    import_dataset: Import,  # noqa: F811
) -> None:
    lists, _ = fixture_result(env, import_dataset, "same-instant-rewritten")

    response = lists.get(CASES, activity=SECRET_ACTIVITY, kind="missing")

    assert response.status_code == 422, response.text
    assert response.json()["type"] == f"{PROBLEM}unknown-activity"
    assert "1" in response.json()["detail"]
    assert SECRET_ACTIVITY not in response.text
    # An activity that only the model names is one of the result: its list is empty.
    assert lists.one(CASES, activity="Escalate", kind="missing")["items"] == []


def test_what_does_not_exist_is_not_found(
    env: Env,
    import_dataset: Import,  # noqa: F811
) -> None:
    lists, _ = fixture_result(env, import_dataset, "same-instant-rewritten")
    elsewhere = Lists(env, str(uuid.uuid4()))
    reads: list[tuple[str, int | None, dict[str, Any]]] = [
        (ACTIVITIES, None, {}),
        (FORMS, None, {}),
        (FORM, 1, {}),
        (STEPS, 1, {}),
        (ALIGNMENT, 1, {}),
        (CASES, None, {}),
        (CASES, None, {"form": 1}),
        (DEVIATIONS, None, {"case_id": "J1"}),
    ]
    for template, number, params in reads:
        response = elsewhere.get(template, number, **params)
        assert response.status_code == 404, (template, response.text)
        assert response.json()["type"] == f"{PROBLEM}conformance-result-not-found"

    for template, number, params in (
        (FORM, 4, {}),
        (STEPS, 4, {}),
        (ALIGNMENT, 4, {}),
        (CASES, None, {"form": 4}),
    ):
        response = lists.get(template, number, **params)
        assert response.status_code == 404, (template, response.text)
        assert response.json()["type"] == f"{PROBLEM}conformance-form-not-found"


@pytest.mark.parametrize(
    ("params", "why"),
    [
        ({"verdict": "conforming"}, {"verdict": "conforming", "not_listed": None}),
        ({"reason": "order"}, {"reason": "order", "not_listed": None}),
        ({"reason": "limit"}, {"reason": "limit", "not_listed": None}),
        ({"not_listed": "result"}, {"verdict": "deviating", "not_listed": "result"}),
    ],
    ids=["conforming", "order", "limit", "not listed"],
)
def test_a_form_without_an_alignment_says_why(
    params: dict[str, Any],
    why: dict[str, Any],
    env: Env,
    import_dataset: Import,  # noqa: F811
) -> None:
    lists, _ = noisy(env, import_dataset, budgets=SMALL)
    form = lists.all(FORMS, **params)[0]

    response = lists.get(ALIGNMENT, form["number"])

    assert response.status_code == 404, response.text
    assert response.json()["type"] == f"{PROBLEM}alignment-not-available"
    assert form["cost"] is None
    assert {name: form[name] for name in why} == why
    # Nothing of an explanation exists for its cases either.
    for case in lists.all(CASES, form=form["number"]):
        assert case["cost"] is None
        assert lists.all(DEVIATIONS, case_id=case["case_id"]) == []


# --- cursors ----------------------------------------------------------------------------------

_INTEGER_KEYS: list[list[Any]] = [[-1], [2**31], ["1"], [True], [], [1, 2], [None]]
_PAIR_KEYS: list[list[Any]] = [[1], ["1", 1], [-1, 1], [1, 2**31], [1, True], [1, 2, 3]]
_TEXT_KEYS: list[list[Any]] = [[1], ["\ud800"], ["a\x00"], [], ["a", "b"], [None]]


def paged_reads(lists: Lists) -> list[tuple[str, str, int | None, dict[str, Any], list[list[Any]]]]:
    """Each paged list with a name, its arguments and keys that are not ones it issued."""
    return [
        ("activities", ACTIVITIES, None, {}, _INTEGER_KEYS),
        ("forms", FORMS, None, {}, _PAIR_KEYS),
        ("steps", STEPS, 1, {}, _INTEGER_KEYS),
        ("alignment", ALIGNMENT, 1, {}, _INTEGER_KEYS),
        ("cases", CASES, None, {}, _TEXT_KEYS),
        ("deviations", DEVIATIONS, None, {"case_id": "J3"}, _INTEGER_KEYS),
    ]


def scope_of(name: str, result_id: str) -> str:
    parameters: dict[str, tuple[str, list[Any]]] = {
        "activities": ("conformance-activities/1", [None] * 3),
        "forms": ("conformance-forms/1", [None] * 6),
        "steps": ("conformance-form-steps/1", [1]),
        "alignment": ("conformance-alignment/1", [1]),
        "cases": ("conformance-cases/1", [None] * 10),
        "deviations": ("conformance-deviations/1", ["J3"]),
    }
    scope, rest = parameters[name]
    return cursor_scope(scope, result_id, *rest)


def test_a_cursor_that_a_list_did_not_issue_is_refused(
    env: Env,
    import_dataset: Import,  # noqa: F811
) -> None:
    lists, result = fixture_result(env, import_dataset, "same-instant-rewritten")
    beside = checked_under(env, uuid.UUID(result["dataset_id"]), result["model"]["id"], SMALL)
    other = Lists(env, beside["id"])
    reads = paged_reads(lists)
    issued = {
        name: lists.one(template, number, limit=1, **params)["next_cursor"]
        for name, template, number, params, _ in reads
    }
    assert all(issued.values())

    def refused(
        of: Lists, template: str, number: int | None, params: dict[str, Any], cursor: str, code: str
    ) -> None:
        response = of.get(template, number, cursor=cursor, **params)
        assert response.status_code == 400, (template, code, response.text)
        assert response.json()["type"] == f"{PROBLEM}{code}"

    for name, template, number, params, keys in reads:
        # The cursor of another result, of each other list, and of no list.
        refused(other, template, number, params, issued[name], "cursor-mismatch")
        for elsewhere, cursor in issued.items():
            if elsewhere != name:
                refused(lists, template, number, params, cursor, "cursor-mismatch")
        refused(lists, template, number, params, "not-a-cursor", "invalid-cursor")
        scope = scope_of(name, lists.result_id)
        for key in keys:
            forged = encode_cursor(key, scope=scope)
            refused(lists, template, number, params, forged, "invalid-cursor")

    # Another form or another case is another list. The narrowed lists have their own test.
    changed: list[tuple[str, int | None, dict[str, Any]]] = [
        (STEPS, 2, {}),
        (ALIGNMENT, 2, {}),
        (DEVIATIONS, None, {"case_id": "J1"}),
    ]
    for template, number, parameter in changed:
        name = next(name for name, listed, *_ in reads if listed == template)
        refused(lists, template, number, parameter, issued[name], "cursor-mismatch")


def test_a_cursor_holds_only_for_the_value_of_every_parameter_it_was_issued_with(
    env: Env,
    import_dataset: Import,  # noqa: F811
) -> None:
    lists, result = noisy(env, import_dataset)
    under_small = checked_under(env, uuid.UUID(result["dataset_id"]), result["model"]["id"], SMALL)
    limited = Lists(env, under_small["id"])
    names = [row["activity"] for row in lists.all(ACTIVITIES)]
    numbers = [form["number"] for form in lists.all(FORMS)[:2]]
    flags: list[Any] = [True, False, None]  # None: the parameter is not given
    verdicts: list[Any] = ["deviating", "conforming", "undetermined", None]
    reasons: list[Any] = ["order", "limit", None]
    scopes: list[Any] = ["form", "result", None]
    case_ids: list[Any] = ["INC-000001", "INC-000002", None]

    # (list, parameter, its values, parameters held fixed beside it)
    narrowings: list[tuple[str, str, list[Any], dict[str, Any]]] = [
        (ACTIVITIES, "deviating", flags, {}),
        (ACTIVITIES, "in_model", flags, {}),
        (ACTIVITIES, "in_log", flags, {}),
        (FORMS, "verdict", verdicts, {}),
        (FORMS, "reason", reasons, {}),
        (FORMS, "limit_scope", scopes, {}),
        (FORMS, "may_be_incomplete", flags, {}),
        (FORMS, "not_listed", scopes, {}),
        (FORMS, "order_dependent", flags, {}),
        (CASES, "case_id", case_ids, {}),
        (CASES, "verdict", ["without_steps", *verdicts], {}),
        (CASES, "reason", reasons, {}),
        (CASES, "limit_scope", scopes, {}),
        (CASES, "may_be_incomplete", flags, {}),
        (CASES, "not_listed", scopes, {}),
        (CASES, "with_other_events", flags, {}),
        (CASES, "form", [*numbers, None], {}),
        (CASES, "activity", names, {"kind": "extra"}),
        (CASES, "kind", ["extra", "missing"], {"activity": "Close"}),
    ]

    documented = create_app(env.settings).openapi()["paths"]
    for template in (ACTIVITIES, FORMS, CASES):
        taken = {
            parameter["name"]
            for parameter in documented[template]["get"]["parameters"]
            if parameter["in"] == "query"
        }
        covered = {name for of_list, name, *_ in narrowings if of_list == template}
        assert covered == taken - {"cursor", "limit"}, template

    for template, name, values, fixed in narrowings:
        of = limited if name in ("reason", "limit_scope", "not_listed") else lists
        asked = [fixed if value is None else {**fixed, name: value} for value in values]
        for params in asked:
            cursor = of.one(template, limit=1, **params)["next_cursor"]
            if cursor is not None:
                break
        assert cursor is not None, (template, name)
        # A case ID gives one row at most, so only the list without it has a second page.
        assert name in params or name == "case_id", (template, name)

        for other in asked:
            if other == params:
                continue
            response = of.get(template, cursor=cursor, **other)
            assert response.status_code == 400, (template, name, other, response.text)
            assert response.json()["type"] == f"{PROBLEM}cursor-mismatch"


# --- the timeout, older versions, demo mode ---------------------------------------------------


@pytest.mark.parametrize(
    ("template", "number", "params", "table"),
    [
        (ACTIVITIES, None, {}, "conformance_activity"),
        (FORMS, None, {}, "conformance_form"),
        (FORM, 1, {}, "conformance_form"),
        (STEPS, 1, {}, "conformance_form"),
        (ALIGNMENT, 1, {}, "conformance_form"),
        (CASES, None, {"case_id": SECRET_CASE}, "conformance_case"),
        (DEVIATIONS, None, {"case_id": SECRET_CASE}, "conformance_deviation"),
    ],
    ids=["activities", "forms", "form", "steps", "alignment", "cases", "deviations"],
)
def test_a_read_that_takes_too_long_is_stopped(
    template: str,
    number: int | None,
    params: dict[str, Any],
    table: str,
    env: Env,
    import_dataset: Import,  # noqa: F811
) -> None:
    lists, _ = fixture_result(env, import_dataset, "same-instant-rewritten")
    impatient = env.settings.model_copy(update={"provenance_timeout_ms": 200})

    with environment(impatient, env.engine) as hurried, env.engine.connect() as other:
        other.execute(text(f"LOCK TABLE {table} IN ACCESS EXCLUSIVE MODE"))
        response = Lists(hurried, lists.result_id).get(template, number, **params)
        other.rollback()

    assert response.status_code == 503, response.text
    assert response.json()["type"] == f"{PROBLEM}provenance-timeout"
    assert SECRET_CASE not in response.text


@contextmanager
def deleted_before(
    env: Env, result: dict[str, Any], statement: int
) -> Iterator[list[dict[str, Any]]]:
    """Delete the result, and the job that answers for it, just before the ``statement``-th
    statement of the API's session, as the deletion of its dataset would between two statements of
    a read. Gives the list that holds the result once that has happened."""
    seen: list[Any] = []
    gone: list[dict[str, Any]] = []

    def before(state: Any) -> None:
        seen.append(state)
        if len(seen) != statement:
            return
        with env.engine.begin() as connection:
            connection.execute(
                text("DELETE FROM conformance_job WHERE dataset_id = :id"),
                {"id": result["dataset_id"]},
            )
            connection.execute(
                text("DELETE FROM conformance_result WHERE id = :id"), {"id": result["id"]}
            )
        gone.append(result)

    event.listen(Session, "do_orm_execute", before)
    try:
        yield gone
    finally:
        event.remove(Session, "do_orm_execute", before)


@pytest.mark.parametrize(
    ("template", "number", "params"),
    [
        (ACTIVITIES, None, {}),
        (FORMS, None, {}),
        (FORM, 1, {}),
        (STEPS, 1, {}),
        (ALIGNMENT, 1, {}),
        (CASES, None, {}),
        (CASES, None, {"form": 1}),
        (CASES, None, {"activity": "Close", "kind": "missing"}),
        (DEVIATIONS, None, {"case_id": "J3"}),
    ],
    ids=[
        "activities",
        "forms",
        "form",
        "steps",
        "alignment",
        "cases",
        "cases of a form",
        "cases of an activity",
        "deviations",
    ],
)
def test_a_result_deleted_between_the_statements_of_a_read_is_not_found(
    template: str,
    number: int | None,
    params: dict[str, Any],
    env: Env,
    import_dataset: Import,  # noqa: F811
) -> None:
    lists, result = fixture_result(env, import_dataset, "same-instant-rewritten")
    dataset, model_id = uuid.UUID(result["dataset_id"]), result["model"]["id"]

    # Before the first statement, then before the second, until the read has no more of them.
    statement = 1
    while True:
        with deleted_before(env, result, statement) as gone:
            response = lists.get(template, number, **params)
        if not gone:
            break
        assert response.status_code == 404, (statement, response.text)
        assert response.json()["type"] == f"{PROBLEM}conformance-result-not-found"
        assert checked(env, dataset, model_id)["id"] == result["id"]  # stored again
        statement += 1

    assert response.status_code == 200, response.text
    # The timeout, the result, at least one read, and the result again.
    assert statement > 4


def test_a_result_of_an_older_version_keeps_its_lists_beside_a_newer_one(
    env: Env,
    import_dataset: Import,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    lists, result = fixture_result(env, import_dataset, "same-instant-rewritten")
    before = [lists.all(template) for template in (ACTIVITIES, FORMS, CASES)]

    for module in (identity, pipeline, service):
        monkeypatch.setattr(module, "ALGORITHM_VERSION", "1.1.0")
    newer = checked(env, uuid.UUID(result["dataset_id"]), result["model"]["id"])

    assert newer["id"] != result["id"]
    assert [lists.all(template) for template in (ACTIVITIES, FORMS, CASES)] == before
    assert lists.all(DEVIATIONS, case_id="J3")
    assert [Lists(env, newer["id"]).all(t) for t in (ACTIVITIES, FORMS, CASES)] == before


def test_demo_mode_serves_the_seven_reads(
    env: Env,
    import_dataset: Import,  # noqa: F811
    ingestion_settings: Settings,
) -> None:
    lists, _ = fixture_result(env, import_dataset, "same-instant-rewritten")
    reads: list[tuple[str, int | None, dict[str, Any]]] = [
        (ACTIVITIES, None, {}),
        (FORMS, None, {}),
        (FORM, 1, {}),
        (STEPS, 1, {}),
        (ALIGNMENT, 1, {}),
        (CASES, None, {}),
        (DEVIATIONS, None, {"case_id": "J3"}),
    ]
    local = [lists.one(template, number, **params) for template, number, params in reads]
    demo_settings = ingestion_settings.model_copy(update={"mode": Mode.DEMO, "docs_enabled": False})

    with environment(demo_settings, env.engine) as demo:
        shown = Lists(demo, lists.result_id)
        served = [shown.one(template, number, **params) for template, number, params in reads]

    assert served == local


# --- the answers that the interface tests read ------------------------------------------------

_SHOWN_RESULT = "00000000-0000-4000-8000-000000000021"


def test_the_recorded_answers_of_the_lists_are_what_the_api_gives(
    env: Env,
    import_dataset: Import,  # noqa: F811
    tmp_path: Path,
) -> None:
    """The noisy ITSM log under the ITSM model, at the default budgets and at small ones, and
    for the events that are not steps the log that has them. On a difference the new answers are
    written to ``dist/conformance-responses/`` for the engineer to review and copy."""
    dataset = imported_log(import_dataset, "itsm-noisy")
    model = reference(env, "itsm.json")
    lists = Lists(env, checked(env, dataset, model)["id"])
    limited = Lists(env, checked_under(env, dataset, model, SMALL)["id"])
    populated = Lists(env, _populations(env, import_dataset, tmp_path)["id"])

    forms = lists.all(FORMS)
    deviating = [form for form in forms if form["verdict"] == "deviating"]
    one_order = next(form["number"] for form in deviating if not form["order_dependent"])
    several = next(form["number"] for form in deviating if form["order_dependent"])
    unlisted = limited.all(FORMS, not_listed="result")[0]["number"]
    extra = next(a["activity"] for a in lists.all(ACTIVITIES) if a["extra"])
    case_id = next(c["case_id"] for c in lists.all(CASES) if (c["cost"] or 0) >= 2)

    refused = limited.get(ALIGNMENT, unlisted)
    assert refused.status_code == 404, refused.text
    problem = refused.json()
    for member in ("detail", "instance"):
        problem[member] = problem[member].replace(limited.result_id, _SHOWN_RESULT)
    answers = {
        "forms-first-page": lists.one(FORMS, limit=10),
        "forms-deviating": lists.one(FORMS, verdict="deviating"),
        "form-deviating": lists.one(FORM, one_order),
        "form-deviating-steps": lists.one(STEPS, one_order),
        "form-deviating-alignment": lists.one(ALIGNMENT, one_order),
        "form-several-orders": lists.one(FORM, several),
        "form-several-orders-steps": lists.one(STEPS, several),
        "form-several-orders-alignment": lists.one(ALIGNMENT, several),
        "form-not-listed": limited.one(FORM, unlisted),
        "form-not-listed-alignment": problem,
        "activities": lists.one(ACTIVITIES),
        "cases-first-page": lists.one(CASES, limit=10),
        "cases-may-be-incomplete": lists.one(CASES, verdict="deviating", may_be_incomplete=True),
        "cases-with-extra-activity": lists.one(CASES, activity=extra, kind="extra"),
        "cases-with-other-events": populated.one(CASES, with_other_events=True),
        "case": lists.one(CASES, case_id=case_id),
        "case-deviations": lists.one(DEVIATIONS, case_id=case_id),
        "case-unknown": lists.one(CASES, case_id="INC-999999"),
    }

    # Each answer shows what its name says.
    assert answers["forms-first-page"]["next_cursor"] is not None
    assert answers["form-not-listed"]["not_listed"] == "result"
    for name in ("cases-may-be-incomplete", "cases-with-extra-activity"):
        assert answers[name]["items"], name
    assert answers["cases-with-other-events"]["items"]
    assert len(answers["case-deviations"]["items"]) >= 2
    assert answers["case-unknown"]["items"] == []

    _compare_recorded(answers, {})


# A case whose two steps share their instant, under a model that has a step between them: the
# alignment places the missing step inside the instant. No committed log shows that.
_WITHIN_INSTANT_LOG = """case_id,activity,timestamp,lifecycle
1,Open,2026-01-01T09:00:00Z,complete
1,Close,2026-01-01T09:00:00Z,complete
"""


def places_shown(steps: list[dict[str, Any]], moves: list[dict[str, Any]]) -> set[str]:
    """Where an alignment has its missing steps, and whether one of its extra steps is of an
    activity that the form holds more than once."""
    read, shown = 0, set()
    held = Counter(step["activity"] for step in steps)
    for move in moves:
        if move["kind"] != "missing":
            if move["kind"] == "extra" and held[move["activity"]] > 1:
                shown.add("repeated-extra")
            read += 1
        elif read == 0:
            shown.add("missing-first")
        elif read == len(steps):
            shown.add("missing-last")
        elif steps[read - 1]["instant"] == steps[read]["instant"]:
            shown.add("missing-within-instant")
        else:
            shown.add("missing-between")
    return shown


def page_of_a_form(lists: Lists, name: str, number: int) -> dict[str, Any]:
    """The answers of one form's page, and the deviations of its first case."""
    case_id = lists.all(CASES, form=number)[0]["case_id"]
    return {
        name: lists.one(FORM, number),
        f"{name}-steps": lists.one(STEPS, number),
        f"{name}-alignment": lists.one(ALIGNMENT, number),
        f"{name}-deviations": lists.one(DEVIATIONS, case_id=case_id),
    }


def test_the_recorded_answers_of_the_states_of_the_pages_are_what_the_api_gives(
    env: Env,
    import_dataset: Import,  # noqa: F811
    tmp_path: Path,
) -> None:
    """Forms of each verdict, a run that both check budgets stop, a form that one form's limit
    leaves unlisted, second pages, activities that only the log or only the model has, and each
    place of a missing step."""
    dataset = imported_log(import_dataset, "itsm-noisy")
    model = reference(env, "itsm.json")
    lists = Lists(env, checked(env, dataset, model)["id"])
    small = checked_under(env, dataset, model, SMALL)
    limited = Lists(env, small["id"])
    scoped = Lists(env, checked_under(env, dataset, model, BOTH_SCOPES)["id"])
    (tmp_path / "populations").mkdir()
    populated = _populations(env, import_dataset, tmp_path / "populations")
    log = tmp_path / "within-instant.csv"
    log.write_text(_WITHIN_INSTANT_LOG)
    gap_model = import_model(
        env,
        document(
            {"sequence": [{"activity": "Open"}, {"activity": "Check"}, {"activity": "Close"}]},
            "Open, check, close",
        ),
    )
    gap = Lists(env, checked(env, import_dataset(log, "within", MAPPING), gap_model)["id"])

    forms = lists.all(FORMS)
    conforming = next(f["number"] for f in forms if f["verdict"] == "conforming")
    undetermined = next(f["number"] for f in forms if f["reason"] == "order")
    by_form = limited.all(FORMS, limit_scope="form")[0]["number"]
    by_result = limited.all(FORMS, limit_scope="result")[0]["number"]
    unlisted = scoped.all(FORMS, not_listed="form")[0]["number"]
    first_forms = lists.one(FORMS, limit=10)
    first_cases = lists.one(CASES, limit=10)

    refused = scoped.get(ALIGNMENT, unlisted)
    assert refused.status_code == 404, refused.text
    problem = refused.json()
    for member in ("detail", "instance"):
        # The result of these budgets is recorded as result-not-listed-both under this ID.
        problem[member] = problem[member].replace(
            scoped.result_id, "00000000-0000-4000-8000-000000000020"
        )

    answers: dict[str, Any] = {
        "form-conforming": lists.one(FORM, conforming),
        "form-conforming-steps": lists.one(STEPS, conforming),
        "form-undetermined-order": lists.one(FORM, undetermined),
        "form-undetermined-order-steps": lists.one(STEPS, undetermined),
        "result-small-budgets": small,
        "forms-reason-limit": limited.one(FORMS, reason="limit"),
        "form-unchecked-form": limited.one(FORM, by_form),
        "form-unchecked-result": limited.one(FORM, by_result),
        "cases-limit-form": limited.one(CASES, reason="limit", limit_scope="form"),
        "cases-limit-result": limited.one(CASES, reason="limit", limit_scope="result"),
        "form-not-listed-form": scoped.one(FORM, unlisted),
        "form-not-listed-form-alignment": problem,
        "activities-populations": Lists(env, populated["id"]).one(ACTIVITIES),
        "result-populations": populated,  # recorded already: the activities are of this result
        "forms-second-page": lists.one(FORMS, limit=10, cursor=first_forms["next_cursor"]),
        "cases-second-page": lists.one(CASES, limit=10, cursor=first_cases["next_cursor"]),
    }

    # The first deviating form in budget order with one deviation at each place.
    wanted = ["missing-first", "missing-between", "missing-last", "repeated-extra"]
    for form in (f for f in forms if f["cost"] == 1):
        shown = places_shown(lists.all(STEPS, form["number"]), lists.all(ALIGNMENT, form["number"]))
        for place in [place for place in wanted if place in shown]:
            wanted.remove(place)
            answers |= page_of_a_form(lists, f"form-{place}", form["number"])
    assert wanted == []
    answers |= page_of_a_form(gap, "form-missing-within-instant", 1)

    # Each answer shows what its name says.
    assert small["budgets"]["check"]["left_out_form"]["forms"] > 0
    assert small["budgets"]["check"]["left_out_result"]["forms"] > 0
    assert answers["form-unchecked-form"]["limit_scope"] == "form"
    assert answers["form-unchecked-result"]["limit_scope"] == "result"
    assert answers["form-not-listed-form"]["not_listed"] == "form"
    for name in ("cases-limit-form", "cases-limit-result", "forms-second-page"):
        assert answers[name]["items"], name
    assert [
        (move["kind"], move["activity"], move["instant"])
        for move in answers["form-missing-within-instant-alignment"]["items"]
    ] == [("synchronous", "Open", 1), ("missing", "Check", None), ("synchronous", "Close", 1)]

    _compare_recorded(
        answers,
        {
            str(dataset): "00000000-0000-4000-8000-000000000017",
            small["id"]: _SHOWN_RESULT,
            populated["id"]: "00000000-0000-4000-8000-000000000016",
            populated["dataset_id"]: "00000000-0000-4000-8000-000000000013",
        },
    )


# --- instants at the edge of a line and of a page ---------------------------------------------


def log_of_one_case(path: Path, instants: list[list[str]]) -> Path:
    """A log of one case: the activities of each instant, a minute after the one before."""
    start = datetime(2026, 1, 1, 9, tzinfo=UTC)
    rows = ["case_id,activity,timestamp,lifecycle"]
    for minute, names in enumerate(instants):
        at = (start + timedelta(minutes=minute)).strftime("%Y-%m-%dT%H:%M:%SZ")
        rows += [f"1,{name},{at},complete" for name in names]
    path.write_text("\n".join(rows) + "\n")
    return path


def updated_then(*after: object) -> bytes:
    """A model of Open, Update one or more times, then ``after``."""
    blocks = [{"activity": "Open"}, {"repeat": {"activity": "Update"}}, *after]
    return document({"sequence": blocks}, "Open, updates, close")


# A case with three events that are not steps.
_OTHER_EVENTS_LOG = """case_id,activity,timestamp,lifecycle
1,Open,2026-01-01T09:00:00Z,complete
1,Work,2026-01-01T09:10:00Z,start
1,Work,2026-01-01T09:20:00Z,suspend
1,Work,2026-01-01T09:30:00Z,resume
1,Work,2026-01-01T10:00:00Z,complete
1,Close,2026-01-01T11:00:00Z,complete
"""


def test_the_recorded_answers_at_the_edges_and_of_single_cases_are_what_the_api_gives(
    env: Env,
    import_dataset: Import,  # noqa: F811
    tmp_path: Path,
) -> None:
    """A form whose first steps end inside an instant, forms whose steps and whose alignment go
    on to a second page inside an instant, and one case of each kind as the list of cases
    narrowed to its ID answers it."""

    def built(log: Path, model: bytes) -> tuple[Lists, dict[str, Any]]:
        dataset = import_dataset(log, log.stem, MAPPING)
        result = checked(env, dataset, import_model(env, model))
        return Lists(env, result["id"]), result

    comments = {"repeat": {"activity": "Comment"}}
    review, close = {"activity": "Review"}, {"activity": "Close"}
    together = [{"activity": name} for name in ("Approve", "Assign", "Notify", "Record")]
    cut, _ = built(
        log_of_one_case(
            tmp_path / "cut-line.csv",
            [
                ["Open"],
                *[["Update"]] * 27,
                ["Approve", "Assign", "Notify"],
                ["Comment"],
                ["Comment"],
                ["Escalate"],
                ["Close"],
            ],
        ),
        updated_then({"parallel": together[:3]}, comments, review, close),
    )
    stepped, _ = built(
        log_of_one_case(
            tmp_path / "long-steps.csv",
            [
                ["Open"],
                *[["Update"]] * 197,
                ["Approve", "Assign", "Notify", "Record"],
                ["Comment"],
                ["Comment"],
                ["Close"],
            ],
        ),
        updated_then({"parallel": together}, comments, review, close),
    )
    moved, _ = built(
        log_of_one_case(
            tmp_path / "long-alignment.csv",
            [["Open"], *[["Update"]] * 497, ["Approve", "Close"], ["Comment"], ["Comment"]],
        ),
        updated_then(together[0], review, close, comments),
    )
    log = tmp_path / "other-events.csv"
    log.write_text(_OTHER_EVENTS_LOG)
    other, other_result = built(
        log,
        document(
            {"sequence": [{"activity": "Open"}, {"activity": "Work"}, close]}, "Open, work, close"
        ),
    )

    first_steps = stepped.one(STEPS, 1, limit=200)
    first_moves = moved.one(ALIGNMENT, 1, limit=500)
    answers: dict[str, Any] = {
        "forms-cut-line": cut.one(FORMS),
        "form-cut-line": cut.one(FORM, 1),
        "form-cut-line-steps": cut.one(STEPS, 1),
        "form-cut-line-alignment": cut.one(ALIGNMENT, 1),
        "cases-cut-line": cut.one(CASES),
        "case-cut-line": cut.one(CASES, case_id="1"),
        "case-cut-line-deviations": cut.one(DEVIATIONS, case_id="1"),
        "form-long-steps": stepped.one(FORM, 1),
        "form-long-steps-first-page": first_steps,
        "form-long-steps-second-page": stepped.one(
            STEPS, 1, limit=200, cursor=first_steps["next_cursor"]
        ),
        "form-long-alignment": moved.one(FORM, 1),
        "form-long-alignment-first-page": first_moves,
        "form-long-alignment-second-page": moved.one(
            ALIGNMENT, 1, limit=500, cursor=first_moves["next_cursor"]
        ),
        "case-other-events": other.one(CASES, case_id="1"),
        "result-other-events": other_result,
    }

    # Each answer shows what its name says.
    form = answers["form-cut-line"]
    assert form["verdict"] == "deviating"
    assert form["instants"] == [1] * 28 + [3] + [1] * 4
    assert len(form["first_steps"]) == 30
    assert form["first_steps"][28:] == ["Approve", "Assign"]  # Notify is of the same instant
    assert sorted(
        (deviation["kind"], deviation["activity"])
        for deviation in answers["case-cut-line-deviations"]["items"]
    ) == [("extra", "Escalate"), ("missing", "Review")]
    # Both pages of steps hold steps of the instant of four.
    page, rest = first_steps["items"], answers["form-long-steps-second-page"]["items"]
    assert (len(page), len(rest)) == (200, 5)
    assert [step["instant"] for step in page[-3:] + rest[:3]] == [198, 199, 199, 199, 199, 200]
    # The first page of the alignment ends with a missing step inside an instant.
    page, rest = first_moves["items"], answers["form-long-alignment-second-page"]["items"]
    assert (len(page), len(rest)) == (500, 3)
    assert [(move["kind"], move["activity"], move["instant"]) for move in page[-2:] + rest[:1]] == [
        ("synchronous", "Approve", 499),
        ("missing", "Review", None),
        ("synchronous", "Close", 499),
    ]
    [case] = answers["case-other-events"]["items"]
    assert case["other_events"] == 3

    # One case of each kind, from the noisy ITSM log.
    dataset = imported_log(import_dataset, "itsm-noisy")
    model = reference(env, "itsm.json")
    lists = Lists(env, checked(env, dataset, model)["id"])
    small = Lists(env, checked_under(env, dataset, model, SMALL)["id"])
    scoped = Lists(env, checked_under(env, dataset, model, BOTH_SCOPES)["id"])
    kinds: list[tuple[str, Lists, dict[str, Any]]] = [
        ("case-undetermined-order", lists, {"reason": "order"}),
        ("case-undetermined-limit-form", small, {"reason": "limit", "limit_scope": "form"}),
        ("case-undetermined-limit-result", small, {"reason": "limit", "limit_scope": "result"}),
        ("case-not-listed-form", scoped, {"not_listed": "form"}),
        ("case-not-listed-result", small, {"not_listed": "result"}),
    ]
    for name, found, narrowed in kinds:
        case_id = found.all(CASES, **narrowed)[0]["case_id"]
        answers[name] = found.one(CASES, case_id=case_id)
        answers[f"{name}-deviations"] = found.one(DEVIATIONS, case_id=case_id)
        [case] = answers[name]["items"]
        assert {member: case[member] for member in narrowed} == narrowed, name
        assert answers[f"{name}-deviations"]["items"] == [], name

    _compare_recorded(
        answers,
        {
            other_result["id"]: "00000000-0000-4000-8000-000000000031",
            other_result["dataset_id"]: "00000000-0000-4000-8000-000000000032",
        },
    )
