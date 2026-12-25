"""AC-5 and the second half of AC-4, over the API against real PostgreSQL.

The table "Every number of the interface, and where it comes from" (data model, section 4) is
walked row by row for the three clean logs, the three noisy logs, ``itsm-small`` with its times
cut to the hour and to the day, and the fixture with lifecycle events. Every expected value is
counted from the lists and from the dataset's own events, never copied from the number under test.

The rewritten order is shown on the noisy ITSM log cut to the hour, where deviating cases have
steps that share an instant.
"""

import csv
import uuid
from collections import Counter
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from itertools import groupby
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import Engine
from test_conformance import (
    Env,
    Import,
    checked,
    environment,
    import_model,
    imported_log,
    manifest,
    reference,
)
from test_conformance_lists import (
    ACTIVITIES,
    ALIGNMENT,
    CASES,
    DEVIATIONS,
    FORMS,
    SMALL,
    STEPS,
    Lists,
    checked_under,
    every_number,
    selections,
)
from test_conformance_models import FIXTURES, MODELS
from test_discovery import (  # noqa: F401  # fixtures and helpers shared with discovery
    MAPPING,
    SYNTHETIC,
    import_dataset,
)

from pulse.config import Settings

pytestmark = pytest.mark.integration

_HOUR = 13  # "2026-01-05T08"
_DAY = 10  # "2026-01-05"


@pytest.fixture
def env(ingestion_settings: Settings, sync_engine: Engine) -> Iterator[Env]:
    with environment(ingestion_settings, sync_engine) as found:
        yield found


# --- the logs ---------------------------------------------------------------------------------


def cut_log(source: Path, target: Path, keep: int, *, reverse: bool = False) -> Path:
    """``source`` with every time cut to its first ``keep`` characters. With ``reverse``, the
    events of one case that then share a time are written in the opposite order."""
    with source.open(newline="") as handle:
        reader = csv.DictReader(handle)
        fields = list(reader.fieldnames or [])
        rows = list(reader)
    zero = {_HOUR: ":00:00+00:00", _DAY: "T00:00:00+00:00"}[keep]
    for row in rows:
        assert row["timestamp"].endswith("+00:00")
        row["timestamp"] = row["timestamp"][:keep] + zero
    if reverse:
        places: dict[tuple[str, str], list[int]] = {}
        for place, row in enumerate(rows):
            places.setdefault((row["case_id"], row["timestamp"]), []).append(place)
        written = list(rows)
        for group in places.values():
            for place, other in zip(group, reversed(group), strict=True):
                written[place] = rows[other]
        rows = written
    with target.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fields, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    return target


def _committed(folder: str, model: str) -> Callable[[Env, Import, Path], tuple[uuid.UUID, str]]:
    def build(env: Env, load: Import, tmp_path: Path) -> tuple[uuid.UUID, str]:
        return imported_log(load, folder), reference(env, model)

    return build


def _cut(keep: int) -> Callable[[Env, Import, Path], tuple[uuid.UUID, str]]:
    def build(env: Env, load: Import, tmp_path: Path) -> tuple[uuid.UUID, str]:
        folder = SYNTHETIC / "itsm-small"
        log = cut_log(folder / "events.csv", tmp_path / f"cut-{keep}.csv", keep)
        dataset = load(log, log.stem, manifest(folder)["mapping"]["csv_json"])
        return dataset, reference(env, "itsm.json")

    return build


def _lifecycle(env: Env, load: Import, tmp_path: Path) -> tuple[uuid.UUID, str]:
    folder = FIXTURES / "steps-and-lifecycle"
    dataset = load(folder / "events.csv", "steps-and-lifecycle", MAPPING)
    return dataset, import_model(env, (folder / "model.json").read_bytes())


LOGS = {
    "itsm-small": _committed("itsm-small", "itsm.json"),
    "o2c-small": _committed("o2c-small", "o2c.json"),
    "onboarding-small": _committed("onboarding-small", "onboarding.json"),
    "itsm-noisy": _committed("itsm-noisy", "itsm.json"),
    "o2c-noisy": _committed("o2c-noisy", "o2c.json"),
    "onboarding-noisy": _committed("onboarding-noisy", "onboarding.json"),
    "itsm-small-by-hour": _cut(_HOUR),
    "itsm-small-by-day": _cut(_DAY),
    "steps-and-lifecycle": _lifecycle,
}


# --- reading the sources of the numbers -------------------------------------------------------


def events_of(env: Env, dataset_id: str, case_id: str | None = None) -> list[dict[str, Any]]:
    params: dict[str, Any] = {"limit": 200}
    if case_id is not None:
        params["case_id"] = case_id
    events: list[dict[str, Any]] = []
    while True:
        response = env.api.client.get(f"/api/v1/datasets/{dataset_id}/events", params=params)
        assert response.status_code == 200, response.text
        page = response.json()
        events += page["items"]
        if page["next_cursor"] is None:
            return events
        params["cursor"] = page["next_cursor"]


def is_step(event: dict[str, Any]) -> bool:
    return event["lifecycle"] in (None, "complete")


def read_everything(env: Env, path: str) -> list[dict[str, Any]]:
    params: dict[str, Any] = {"limit": 100}
    items: list[dict[str, Any]] = []
    while True:
        response = env.api.client.get(path, params=params)
        assert response.status_code == 200, response.text
        page = response.json()
        items += page["items"]
        if page["next_cursor"] is None:
            return items
        params["cursor"] = page["next_cursor"]


def blocks_of(block: dict[str, Any]) -> list[dict[str, Any]]:
    """The block and every block inside it."""
    [(kind, inside)] = block.items()
    if kind == "activity":
        return [block]
    children = inside if isinstance(inside, list) else [inside]
    return [block] + [found for child in children for found in blocks_of(child)]


def points_of(steps: list[dict[str, Any]]) -> int:
    """The points of a form (ADR-0045): the first one, and for each instant every multiset of
    its steps but the empty one."""
    total = 1
    for _, of_instant in groupby(steps, key=lambda step: step["instant"]):
        product = 1
        for count in Counter(step["activity"] for step in of_instant).values():
            product *= count + 1
        total += product - 1
    return total


def neighbours_are_those_of_the_alignment(
    moves: list[dict[str, Any]], deviations: list[dict[str, Any]], events: dict[int, dict[str, Any]]
) -> None:
    """A missing step names the records of the nearest moves before and after it that read a
    step: each is a completed event of the case with that move's activity, and there is one
    exactly when there is such a move. An extra step names a completed event of its activity."""
    at = {move["place"]: move for move in moves}
    for row in deviations:
        assert at[row["place"]]["kind"] == row["kind"]
        assert at[row["place"]]["activity"] == row["activity"]
        if row["kind"] == "extra":
            assert events[row["record"]]["activity"] == row["activity"]
            assert is_step(events[row["record"]])
            continue
        for member, side in (
            ("before_record", [m for m in moves if m["place"] < row["place"]][::-1]),
            ("after_record", [m for m in moves if m["place"] > row["place"]]),
        ):
            nearest = next((m for m in side if m["kind"] != "missing"), None)
            if nearest is None:
                assert row[member] is None
            else:
                assert events[row[member]]["activity"] == nearest["activity"]
                assert is_step(events[row[member]])


# --- the table, row by row --------------------------------------------------------------------


@dataclass
class Sources:
    """A result with its lists and the events of its dataset, each read to the last page."""

    env: Env
    result: dict[str, Any]
    lists: Lists
    cases: list[dict[str, Any]]
    forms: list[dict[str, Any]]
    activities: list[dict[str, Any]]
    events: list[dict[str, Any]]

    @property
    def with_step(self) -> set[str]:
        return {event["case_id"] for event in self.events if is_step(event)}


def the_table(env: Env, result: dict[str, Any]) -> None:
    lists = Lists(env, result["id"])
    read = Sources(
        env=env,
        result=result,
        lists=lists,
        cases=lists.all(CASES),
        forms=lists.all(FORMS),
        activities=lists.all(ACTIVITIES),
        events=events_of(env, result["dataset_id"]),
    )
    dataset_page(read)
    named = model_pages(read)
    result_counts(read)
    result_fitness(read)
    result_events_and_activities(read, named)
    result_budgets(read)
    deviations = forms_activities_and_cases(read, named)
    assert set(deviations) == {case["case_id"] for case in read.cases}


def dataset_page(read: Sources) -> None:
    """Per stored result: conforming, deviating and undetermined, of the cases with a completed
    activity."""
    env, result, lists = read.env, read.result, read.lists
    summaries = read_everything(env, f"/api/v1/datasets/{result['dataset_id']}/conformance")
    [summary] = [row for row in summaries if row["id"] == result["id"]]
    for verdict in ("conforming", "deviating", "undetermined"):
        assert summary[verdict] == len(lists.all(CASES, verdict=verdict)), verdict
    for member, narrowed in (
        ("deviating_may_be_incomplete", {"may_be_incomplete": True}),
        ("undetermined_order", {"reason": "order"}),
        ("undetermined_limit", {"reason": "limit"}),
    ):
        assert summary[member] == len(lists.all(CASES, **narrowed)), member
    assert summary["cases_with_steps"] == len(read.with_step)
    assert summary["cases"] == len(read.cases) == len({e["case_id"] for e in read.events})


def model_pages(read: Sources) -> set[str]:
    """The models page and one model. Returns the activities that the model names."""
    env, result = read.env, read.result
    response = env.api.client.get(f"{MODELS}/{result['model']['id']}")
    assert response.status_code == 200, response.text
    model = response.json()
    blocks = blocks_of(model["model"])
    listed = [row for row in read_everything(env, MODELS) if row["id"] == model["id"]]
    [in_list] = listed
    for row in (model, in_list):
        assert row["blocks"] == len(blocks)
        assert row["activities"] == len({b["activity"] for b in blocks if "activity" in b})
        assert row["states"] == result["model_states"]
        assert row["shortest_run"] == result["shortest_run"]
    assert model["results"] == len(read_everything(env, f"{MODELS}/{model['id']}/conformance"))
    return {block["activity"] for block in blocks if "activity" in block}


def result_counts(read: Sources) -> None:
    """Cases with and without a completed activity, events and steps, the verdicts with their
    marks and reasons, and the links above the forms table."""
    result, lists, cases = read.result, read.lists, read.cases
    events, with_step = read.events, read.with_step
    without = lists.all(CASES, verdict="without_steps")
    assert result["cases"] == len(cases)
    assert result["cases_with_steps"] == len(cases) - len(without) == len(with_step)
    assert result["cases_without_steps"] == len(without)
    assert {case["case_id"] for case in without} == {c["case_id"] for c in cases} - with_step
    assert result["events"] == len(events)
    assert result["steps"] == sum(is_step(event) for event in events)
    for params, wanted in selections(result):
        assert len(lists.all(CASES, **params)) == wanted["cases"], params
        assert len(lists.all(FORMS, **params)) == wanted["forms"], params
    assert result["forms"] == len(read.forms)


def result_fitness(read: Sources) -> None:
    """Case fitness and its range, alignment fitness, and what each leaves out."""
    result, lists, cases, with_step = read.result, read.lists, read.cases, read.with_step
    conforming = lists.all(CASES, verdict="conforming")
    deviating = lists.all(CASES, verdict="deviating")
    undetermined = lists.all(CASES, verdict="undetermined")
    assert result["case_fitness"] == {
        "conforming": len(conforming),
        "decided": len(conforming) + len(deviating),
        "with_steps": len(with_step),
        "at_least": len(conforming),
        "at_most": len(conforming) + len(undetermined),
    }
    unlisted = [case for case in deviating if case["cost"] is None]
    aligned = conforming + [case for case in deviating if case["cost"] is not None]
    shortest = result["shortest_run"]
    assert result["alignment_fitness"] == {
        "cost": sum(case["cost"] or 0 for case in cases),
        "worst": sum(case["form"]["step_count"] + shortest for case in aligned),
        "cases": len(aligned),
        "left_out": {"undetermined": len(undetermined), "not_listed": len(unlisted)},
    }
    left_out = [case for scope in ("form", "result") for case in lists.all(CASES, not_listed=scope)]
    assert sorted(c["case_id"] for c in left_out) == [c["case_id"] for c in unlisted]


def result_events_and_activities(read: Sources, named: set[str]) -> None:
    """Events that are not steps, by lifecycle value, with their cases; and the activities that
    only the log or only the model has."""
    result, lists, events = read.result, read.lists, read.events
    others = [event for event in events if not is_step(event)]
    assert result["other_events"] == [
        {"lifecycle": lifecycle, "events": count}
        for lifecycle, count in sorted(Counter(e["lifecycle"] for e in others).items())
    ]
    with_others = lists.all(CASES, with_other_events=True)
    assert result["cases_with_other_events"] == len(with_others)
    assert {case["case_id"]: case["other_events"] for case in with_others} == Counter(
        event["case_id"] for event in others
    )

    steps_of = Counter(event["activity"] for event in events if is_step(event))
    assert result["activities"] == len(read.activities) == len(named | set(steps_of))
    assert result["activities_not_in_model"] == len(lists.all(ACTIVITIES, in_model=False))
    assert result["activities_not_in_model"] == len(set(steps_of) - named)
    assert result["activities_not_in_log"] == len(lists.all(ACTIVITIES, in_log=False))
    assert result["activities_not_in_log"] == len(named - set(steps_of))


def result_budgets(read: Sources) -> None:
    """The budgets, what was used and what they left out."""
    result, lists, forms = read.result, read.lists, read.forms
    check, alignment = result["budgets"]["check"], result["budgets"]["alignment"]
    for scope in ("form", "result"):
        assert check[f"left_out_{scope}"] == {
            "cases": len(lists.all(CASES, reason="limit", limit_scope=scope)),
            "forms": len(lists.all(FORMS, reason="limit", limit_scope=scope)),
        }
        assert alignment[f"left_out_{scope}"] == {
            "cases": len(lists.all(CASES, not_listed=scope)),
            "forms": len(lists.all(FORMS, not_listed=scope)),
        }
    stopped = len(lists.all(FORMS, reason="limit", limit_scope="form"))
    pairs = sum(form["pairs"] or 0 for form in forms)
    assert check["used"] == pairs + check["per_form"] * stopped
    points = sum(
        points_of(lists.all(STEPS, form["number"])) for form in forms if form["cost"] is not None
    )
    assert alignment["used"] == result["model_states"] * points


def forms_activities_and_cases(read: Sources, named: set[str]) -> dict[str, list[dict[str, Any]]]:
    """The forms table and one form, the activities, the cases and one case. Returns the
    deviations of every case."""
    lists, cases, forms, events = read.lists, read.cases, read.forms, read.events
    steps_of = Counter(event["activity"] for event in events if is_step(event))
    moves: dict[int, list[dict[str, Any]]] = {}
    for form in forms:
        assert form["cases"] == len(lists.all(CASES, form=form["number"]))
        if form["cost"] is not None:
            moves[form["number"]] = lists.all(ALIGNMENT, form["number"])
            changes = [m for m in moves[form["number"]] if m["kind"] != "synchronous"]
            assert form["cost"] == len(changes)

    # Activities: steps, extra and missing deviations and their cases.
    deviations = {case["case_id"]: lists.all(DEVIATIONS, case_id=case["case_id"]) for case in cases}
    for activity in read.activities:
        assert activity["steps"] == steps_of[activity["activity"]]
        assert activity["in_model"] == (activity["activity"] in named)
        for kind in ("extra", "missing"):
            found = lists.all(CASES, activity=activity["activity"], kind=kind)
            of_case = {
                case_id: [
                    row
                    for row in rows
                    if (row["activity"], row["kind"]) == (activity["activity"], kind)
                ]
                for case_id, rows in deviations.items()
            }
            assert [c["case_id"] for c in found] == [c for c, rows in of_case.items() if rows]
            assert activity[f"{kind}_cases"] == len(found)
            assert activity[kind] == sum(len(rows) for rows in of_case.values())

    # Cases and one case: the row by its ID, the deviations and their records.
    for case in cases:
        case_id = case["case_id"]
        assert lists.one(CASES, case_id=case_id)["items"] == [case]
        assert len(deviations[case_id]) == (case["cost"] or 0)
        own = [event for event in events if event["case_id"] == case_id]
        assert case["other_events"] == sum(not is_step(event) for event in own)
        if case["cost"]:
            neighbours_are_those_of_the_alignment(
                moves[case["form"]["number"]],
                deviations[case_id],
                {event["source_sequence"]: event for event in own},
            )
    return deviations


@pytest.mark.parametrize("log", list(LOGS))
def test_every_number_of_the_interface_is_the_length_or_sum_of_its_list(
    log: str,
    env: Env,
    import_dataset: Import,  # noqa: F811
    tmp_path: Path,
) -> None:
    dataset, model = LOGS[log](env, import_dataset, tmp_path)
    result = checked(env, dataset, model)

    the_table(env, result)
    every_number(Lists(env, result["id"]), result)


def test_every_number_holds_at_a_budget_that_leaves_forms_and_cases_out(
    env: Env,
    import_dataset: Import,  # noqa: F811
) -> None:
    dataset = imported_log(import_dataset, "itsm-noisy")
    result = checked_under(env, dataset, reference(env, "itsm.json"), SMALL)

    for scope in ("left_out_form", "left_out_result"):
        assert result["budgets"]["check"][scope]["cases"] > 0
    assert result["budgets"]["alignment"]["left_out_result"]["cases"] > 0
    the_table(env, result)


# --- AC-4: the noisy ITSM log, cut to the hour, in two written orders -------------------------

_RECORDS = ("record", "before_record", "after_record")


def test_the_noisy_log_by_the_hour_gives_the_same_result_in_either_written_order(
    env: Env,
    import_dataset: Import,  # noqa: F811
    tmp_path: Path,
) -> None:
    folder = SYNTHETIC / "itsm-noisy"
    mapping = manifest(folder)["mapping"]["csv_json"]
    model = reference(env, "itsm.json")
    results: list[dict[str, Any]] = []
    lists: list[Lists] = []
    for name, reverse in (("as-generated", False), ("reversed", True)):
        log = cut_log(folder / "events.csv", tmp_path / f"{name}.csv", _HOUR, reverse=reverse)
        result = checked(env, import_dataset(log, name, mapping), model)
        results.append(result)
        lists.append(Lists(env, result["id"]))
    first, second = lists

    deviating = first.all(CASES, verdict="deviating")
    rows = [
        {case["case_id"]: of.all(DEVIATIONS, case_id=case["case_id"]) for case in deviating}
        for of in lists
    ]
    # The precondition: listed deviations, and at least one of them names another record.
    assert deviating
    assert any(rows[0].values())
    assert any(
        [one[name] for name in _RECORDS] != [other[name] for name in _RECORDS]
        for case_id in rows[0]
        for one, other in zip(rows[0][case_id], rows[1][case_id], strict=True)
    )

    of_the_file = ("id", "dataset_id", "created_at", "dataset_fingerprint", "checksum")
    assert {k: v for k, v in results[0].items() if k not in of_the_file} == {
        k: v for k, v in results[1].items() if k not in of_the_file
    }
    for template in (ACTIVITIES, FORMS, CASES):
        assert first.all(template) == second.all(template), template
    moves: dict[int, list[dict[str, Any]]] = {}
    for form in first.all(FORMS):
        number = form["number"]
        assert first.all(STEPS, number) == second.all(STEPS, number)
        if form["cost"] is not None:
            moves[number] = first.all(ALIGNMENT, number)
            assert moves[number] == second.all(ALIGNMENT, number)

    def placed(row: dict[str, Any]) -> dict[str, Any]:
        return {name: value for name, value in row.items() if name not in _RECORDS}

    assert {c: [placed(r) for r in of] for c, of in rows[0].items()} == {
        c: [placed(r) for r in of] for c, of in rows[1].items()
    }
    for result, of in zip(results, rows, strict=True):
        for case in deviating:
            if case["cost"] is None:
                continue
            events = events_of(env, result["dataset_id"], case["case_id"])
            neighbours_are_those_of_the_alignment(
                moves[case["form"]["number"]],
                of[case["case_id"]],
                {event["source_sequence"]: event for event in events},
            )
