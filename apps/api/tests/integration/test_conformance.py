"""Checks against real PostgreSQL: request, job, publication, stored result, totals and contract
(ADR-0046).

Expected values come from the hand fixtures in ``datasets/synthetic/conformance-fixtures`` and from
the hand verdicts of the noisy logs, never from the program's own output.
"""

import asyncio
import itertools
import json
import logging
import math
import time
import uuid
from collections import Counter
from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from dataclasses import dataclass, replace
from datetime import datetime
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from psycopg.errors import LockNotAvailable
from sqlalchemy import Connection, Engine, insert, select, text, update
from sqlalchemy.exc import IntegrityError, OperationalError
from test_conformance_models import (
    FIXTURES,
    MODELS,
    PROBLEM,
    RECORDED,
    REPOSITORY,
    _until_a_session_waits_for,
    document,
)
from test_discovery import (  # noqa: F401  # fixtures and helpers shared with discovery
    MAPPING,
    SYNTHETIC,
    RecordingQueue,
    import_dataset,
)
from test_ingestion_api import ContractClient

from pulse.config import Mode, Settings
from pulse.database import create_engine as create_async_engine
from pulse.database import create_sessionmaker
from pulse.leasing import LeasedJobs, LeaseLostError, Outcome
from pulse.main import create_app
from pulse.modules.conformance import identity, pipeline, service
from pulse.modules.conformance import jobs as conformance_jobs
from pulse.modules.conformance.api import get_conformance_queue
from pulse.modules.conformance.engine import Result, check_forms, verdicts
from pulse.modules.conformance.engine import alignment as alignment_engine
from pulse.modules.conformance.models import (
    ConformanceActivity,
    ConformanceCase,
    ConformanceDeviation,
    ConformanceForm,
    ConformanceJob,
    ConformanceResult,
    ReferenceModel,
)
from pulse.modules.conformance.pipeline import FAILURE_TEXTS, ConformancePipeline
from pulse.modules.event_logs.service import (
    DatasetIdentity,
    lock_published_dataset,
    read_dataset_identity,
)
from pulse.observability import configure_logging
from pulse.pagination import cursor_scope, encode_cursor

pytestmark = pytest.mark.integration

CHECKS = "/api/v1/datasets/{dataset_id}/conformance"
OF_MODEL = "/api/v1/reference-models/{model_id}/conformance"
JOB = "/api/v1/conformance-jobs/{job_id}"
RESULT = "/api/v1/conformance-results/{result_id}"
REFERENCE_MODELS = SYNTHETIC / "reference-models"
WRITTEN_HERE = REPOSITORY / "dist" / "conformance-responses"
SECRET_ACTIVITY = "Secret-Activity-Name"  # noqa: S105  # markers that no failure may hold
SECRET_CASE = "Secret-Case-Id"  # noqa: S105
TABLES = (
    "conformance_result",
    "conformance_activity",
    "conformance_form",
    "conformance_case",
    "conformance_deviation",
)

Import = Callable[..., uuid.UUID]


# --- helpers ---------------------------------------------------------------------------------


@dataclass
class Env:
    """The API with a queue that only records, so that a test runs the worker itself."""

    api: ContractClient
    queue: RecordingQueue
    settings: Settings
    engine: Engine


@contextmanager
def environment(settings: Settings, engine: Engine) -> Iterator[Env]:
    app = create_app(settings)
    queue = RecordingQueue()
    app.dependency_overrides[get_conformance_queue] = lambda: queue
    with TestClient(app) as client:
        yield Env(ContractClient(client), queue, settings, engine)


@pytest.fixture
def env(ingestion_settings: Settings, sync_engine: Engine) -> Iterator[Env]:
    with environment(ingestion_settings, sync_engine) as found:
        yield found


def import_model(env: Env, body: bytes) -> str:
    response = env.api.call("POST", MODELS, content=body)
    assert response.status_code in (200, 201), response.text
    model_id: str = response.json()["id"]
    return model_id


def request(env: Env, dataset: uuid.UUID, model_id: str, **kwargs: Any) -> Any:
    return env.api.call(
        "POST",
        CHECKS,
        CHECKS.format(dataset_id=dataset),
        content=json.dumps({"model_id": model_id}),
        **kwargs,
    )


def run(env: Env, job_id: str | uuid.UUID, settings: Settings | None = None) -> Outcome:
    worker = ConformancePipeline(env.engine, settings or env.settings)
    return worker.run(uuid.UUID(str(job_id)))


def get_job(env: Env, job_id: str) -> dict[str, Any]:
    response = env.api.call("GET", JOB, JOB.format(job_id=job_id))
    assert response.status_code == 200, response.text
    answer: dict[str, Any] = response.json()
    return answer


def get_result(env: Env, result_id: str) -> dict[str, Any]:
    response = env.api.call("GET", RESULT, RESULT.format(result_id=result_id))
    assert response.status_code == 200, response.text
    answer: dict[str, Any] = response.json()
    return answer


def requested(env: Env, dataset: uuid.UUID, model_id: str) -> str:
    """The ID of a new pending job."""
    response = request(env, dataset, model_id)
    assert response.status_code == 202, response.text
    job_id: str = response.json()["id"]
    return job_id


def checked(env: Env, dataset: uuid.UUID, model_id: str) -> dict[str, Any]:
    """A check from request to stored result, as the API gives it."""
    job_id = requested(env, dataset, model_id)
    assert run(env, job_id) is Outcome.COMPLETED, get_job(env, job_id)
    return get_result(env, get_job(env, job_id)["outcome_id"])


def rows(engine: Engine, statement: str, **values: Any) -> list[dict[str, Any]]:
    with engine.connect() as connection:
        return [dict(row._mapping) for row in connection.execute(text(statement), values)]


def scalar(engine: Engine, statement: str, **values: Any) -> Any:
    with engine.connect() as connection:
        return connection.execute(text(statement), values).scalar_one()


def stored_results(engine: Engine) -> int:
    total = 0
    for table in TABLES:
        total += scalar(engine, f"SELECT count(*) FROM {table}")  # noqa: S608
    return total


def under_budgets(settings: Settings, budgets: dict[str, dict[str, int]]) -> Settings:
    """Copied without validation: a fixture's budgets are its own."""
    return settings.model_copy(
        update={
            "conformance_check_pairs_per_form": budgets["check"]["per_form"],
            "conformance_check_pairs_per_result": budgets["check"]["per_result"],
            "conformance_alignment_size_per_form": budgets["alignment"]["per_form"],
            "conformance_alignment_size_per_result": budgets["alignment"]["per_result"],
        }
    )


def manifest(folder: Path) -> dict[str, Any]:
    found: dict[str, Any] = json.loads((folder / "manifest.json").read_text())
    return found


def imported_log(import_dataset: Import, folder: str, suffix: str = "csv") -> uuid.UUID:  # noqa: F811
    directory = SYNTHETIC / folder
    mapping = manifest(directory)["mapping"]["xes" if suffix == "xes" else "csv_json"]
    return import_dataset(directory / f"events.{suffix}", f"{folder}-{suffix}", mapping)


def reference(env: Env, name: str) -> str:
    return import_model(env, (REFERENCE_MODELS / name).read_bytes())


# --- every total equals a count over stored rows (AC-5) -------------------------------------------

_CASES = "SELECT count(*) FROM conformance_case WHERE result_id = :id"
_FORMS = "SELECT count(*) FROM conformance_form WHERE result_id = :id"
_ACTIVITIES = "SELECT count(*) FROM conformance_activity WHERE result_id = :id"
_STEP = "(lifecycle IS NULL OR lifecycle = 'complete')"
_OF_FORM = (
    "FROM conformance_case c "
    "JOIN conformance_form f ON f.result_id = c.result_id AND f.number = c.form_number "
    "JOIN conformance_result r ON r.id = c.result_id "
    "WHERE c.result_id = :id"
)
_ALIGNED = f"{_OF_FORM} AND (f.verdict = 'conforming' OR f.cost IS NOT NULL)"
_OF_MODEL = "FROM conformance_result r JOIN reference_model m ON m.id = r.model_id WHERE r.id = :id"

# One statement per count column of a result. ``other_events`` is grouped, and the two sums of
# what a budget used are below.
COUNTS = {
    "events": "SELECT count(*) FROM event WHERE dataset_id = :dataset",
    "steps": f"SELECT count(*) FROM event WHERE dataset_id = :dataset AND {_STEP}",  # noqa: S608
    "cases": _CASES,
    "cases_without_steps": f"{_CASES} AND form_number IS NULL",
    "cases_with_other_events": f"{_CASES} AND other_events > 0",
    "activities": _ACTIVITIES,
    "activities_not_in_model": f"{_ACTIVITIES} AND NOT in_model",
    "activities_not_in_log": f"{_ACTIVITIES} AND steps = 0",
    "forms": _FORMS,
    "model_states": f"SELECT m.states {_OF_MODEL}",
    "shortest_run": f"SELECT m.shortest_run {_OF_MODEL}",
    "conforming": f"{_CASES} AND verdict = 'conforming'",
    "deviating": f"{_CASES} AND verdict = 'deviating'",
    "deviating_may_be_incomplete": f"{_CASES} AND may_be_incomplete",
    "undetermined_order": f"{_CASES} AND reason = 'order'",
    "undetermined_limit_form": f"{_CASES} AND limit_scope = 'form'",
    "undetermined_limit_result": f"{_CASES} AND limit_scope = 'result'",
    "forms_conforming": f"{_FORMS} AND verdict = 'conforming'",
    "forms_deviating": f"{_FORMS} AND verdict = 'deviating'",
    "forms_deviating_may_be_incomplete": f"{_FORMS} AND may_be_incomplete",
    "forms_undetermined_order": f"{_FORMS} AND reason = 'order'",
    "forms_undetermined_limit_form": f"{_FORMS} AND limit_scope = 'form'",
    "forms_undetermined_limit_result": f"{_FORMS} AND limit_scope = 'result'",
    "not_listed_form": f"SELECT count(*) {_OF_FORM} AND f.not_listed = 'form'",
    "not_listed_result": f"SELECT count(*) {_OF_FORM} AND f.not_listed = 'result'",
    "forms_not_listed_form": f"{_FORMS} AND not_listed = 'form'",
    "forms_not_listed_result": f"{_FORMS} AND not_listed = 'result'",
    "aligned_cases": f"SELECT count(*) {_ALIGNED}",
    "alignment_cost": f"SELECT coalesce(sum(f.cost), 0) {_ALIGNED}",
    "alignment_worst": f"SELECT coalesce(sum(f.step_count + r.shortest_run), 0) {_ALIGNED}",
}


def _points_of(steps: list[int], instants: list[int]) -> int:
    """The points of a stored form (ADR-0045): the first one, and for each instant every
    multiset of its steps but the empty one."""
    total, start = 1, 0
    for size in instants:
        total += math.prod(n + 1 for n in Counter(steps[start : start + size]).values()) - 1
        start += size
    return total


def recount(engine: Engine, result_id: str) -> None:
    """Every total of a stored result, counted again from stored rows."""
    result = rows(engine, "SELECT * FROM conformance_result WHERE id = :id", id=result_id)[0]
    of = {"id": result_id, "dataset": result["dataset_id"]}
    for column, statement in COUNTS.items():
        assert result[column] == scalar(engine, statement, **of), column

    others = rows(
        engine,
        "SELECT lifecycle, count(*) AS events FROM event "  # noqa: S608
        f"WHERE dataset_id = :dataset AND NOT {_STEP} GROUP BY lifecycle",
        dataset=result["dataset_id"],
    )
    assert result["other_events"] == {row["lifecycle"]: row["events"] for row in others}

    # What the budgets used (ADR-0046). Every completed check stored its pairs; a form that its
    # own budget stopped took that budget, and one that the result's budget stopped took nothing.
    spent = scalar(
        engine,
        "SELECT coalesce(sum(pairs), 0) + CAST(:per_form AS bigint) "
        "* count(*) FILTER (WHERE limit_scope = 'form') "
        "FROM conformance_form WHERE result_id = :id",
        id=result_id,
        per_form=result["config"]["check"]["per_form"],
    )
    assert result["check_pairs_used"] == spent
    # A search takes its size, known before it starts: the model's states times the form's
    # points. A form that is not listed takes nothing.
    aligned = rows(
        engine,
        "SELECT steps, instants FROM conformance_form WHERE result_id = :id AND cost IS NOT NULL",
        id=result_id,
    )
    points = sum(_points_of(**form) for form in aligned)
    assert result["alignment_size_used"] == result["model_states"] * points

    # The rows of the four tables agree with each other and with the events.
    wrong_forms = rows(
        engine,
        "SELECT f.number FROM conformance_form f WHERE f.result_id = :id AND ("
        "f.step_count <> cardinality(f.steps) OR f.cases <> (SELECT count(*) "
        "FROM conformance_case c WHERE c.result_id = :id AND c.form_number = f.number))",
        id=result_id,
    )
    assert wrong_forms == []
    wrong_cases = rows(
        engine,
        "SELECT c.case_id FROM conformance_case c JOIN conformance_form f "
        "ON f.result_id = c.result_id AND f.number = c.form_number WHERE c.result_id = :id AND ("
        "c.verdict <> f.verdict OR c.reason IS DISTINCT FROM f.reason "
        "OR c.limit_scope IS DISTINCT FROM f.limit_scope "
        "OR c.may_be_incomplete IS DISTINCT FROM f.may_be_incomplete "
        "OR coalesce(f.cost, 0) <> (SELECT count(*) FROM conformance_deviation d "
        "WHERE d.result_id = :id AND d.case_id = c.case_id))",
        id=result_id,
    )
    assert wrong_cases == []
    by_activity = rows(
        engine,
        "SELECT a.activity, a.steps, a.extra, a.missing, a.extra_cases, a.missing_cases, "
        "(SELECT count(*) FROM event e WHERE e.dataset_id = :dataset AND e.activity = a.activity "
        "AND (e.lifecycle IS NULL OR e.lifecycle = 'complete')) AS events, "
        "count(*) FILTER (WHERE d.kind = 'extra') AS extra_rows, "
        "count(*) FILTER (WHERE d.kind = 'missing') AS missing_rows, "
        "count(DISTINCT d.case_id) FILTER (WHERE d.kind = 'extra') AS extra_in, "
        "count(DISTINCT d.case_id) FILTER (WHERE d.kind = 'missing') AS missing_in "
        "FROM conformance_activity a LEFT JOIN conformance_deviation d "
        "ON d.result_id = a.result_id AND d.activity_number = a.number "
        "WHERE a.result_id = :id GROUP BY a.result_id, a.number",
        **of,
    )
    for row in by_activity:
        assert (row["steps"], row["extra"], row["missing"]) == (
            row["events"],
            row["extra_rows"],
            row["missing_rows"],
        )
        assert (row["extra_cases"], row["missing_cases"]) == (row["extra_in"], row["missing_in"])


# --- the hand fixtures, stored (AC-5, AC-6) ----------------------------------------------------


def log_fixtures() -> list[str]:
    """The fixture folders with runs. ``names-and-canonical`` is for the engine directly: its log
    never goes through the import."""
    return [
        folder.name
        for folder in sorted(FIXTURES.iterdir())
        if folder.is_dir()
        and folder.name != "names-and-canonical"
        and "runs" in json.loads((folder / "expected.json").read_text())
    ]


def expected_rows(runs: list[dict[str, Any]], wanted: dict[str, Any]) -> dict[str, Any]:
    """The rows of one run. A later run of a budget fixture holds only what differs from the
    first; the rest follows as the fixtures' README says."""
    base = wanted if "forms" in wanted else runs[0]
    forms = {
        form["number"]: {k: v for k, v in form.items() if k not in ("points", "size")}
        for form in base["forms"]
    }
    for change in wanted.get("forms_that_differ", []):
        form = forms[change["number"]] | change
        if form["cost"] is None:
            form |= {"move_kinds": None, "move_activities": None}
        forms[change["number"]] = form
    of_form = ("verdict", "reason", "limit_scope", "may_be_incomplete")
    cases = [
        case
        if case["form_number"] is None
        else case | {name: forms[case["form_number"]][name] for name in of_form}
        for case in base["cases"]
    ]
    deviations = base["deviations"]
    if "deviation_cases" in wanted:
        deviations = [d for d in deviations if d["case_id"] in wanted["deviation_cases"]]
    activities = []
    for activity in base["activities"]:
        named = [d for d in deviations if d["activity_number"] == activity["number"]]
        extra = [d["case_id"] for d in named if d["kind"] == "extra"]
        missing = [d["case_id"] for d in named if d["kind"] == "missing"]
        activities.append(
            activity
            | {
                "extra": len(extra),
                "missing": len(missing),
                "extra_cases": len(set(extra)),
                "missing_cases": len(set(missing)),
            }
        )
    return {
        "activities": sorted(activities, key=lambda row: row["number"]),
        "forms": [forms[number] for number in sorted(forms)],
        "cases": sorted(cases, key=lambda row: row["case_id"]),
        "deviations": sorted(deviations, key=lambda row: (row["case_id"], row["place"])),
    }


def stored_rows_of(engine: Engine, result_id: str) -> dict[str, Any]:
    of = {"id": result_id}
    return {
        "activities": rows(
            engine,
            "SELECT number, activity, in_model, steps, extra, missing, extra_cases, missing_cases "
            "FROM conformance_activity WHERE result_id = :id ORDER BY number",
            **of,
        ),
        "forms": rows(
            engine,
            "SELECT number, steps, instants, step_count, cases, order_dependent, verdict, reason, "
            "limit_scope, may_be_incomplete, pairs, cost, move_kinds, move_activities, not_listed "
            "FROM conformance_form WHERE result_id = :id ORDER BY number",
            **of,
        ),
        "cases": rows(
            engine,
            "SELECT case_id, form_number, verdict, reason, limit_scope, may_be_incomplete, "
            "other_events FROM conformance_case WHERE result_id = :id ORDER BY case_id",
            **of,
        ),
        "deviations": rows(
            engine,
            "SELECT case_id, place, kind, activity_number, event, before_event, after_event "
            "FROM conformance_deviation WHERE result_id = :id ORDER BY case_id, place",
            **of,
        ),
    }


def answered(wanted: dict[str, Any], budgets: dict[str, dict[str, int]]) -> dict[str, Any]:
    """What the API answers for a result with these hand-computed columns."""

    def count(cases: str, forms: str) -> dict[str, int]:
        return {"cases": wanted[cases], "forms": wanted[forms]}

    reasons = ("undetermined_order", "undetermined_limit_form", "undetermined_limit_result")
    undetermined = sum(wanted[name] for name in reasons)
    with_steps = wanted["cases"] - wanted["cases_without_steps"]
    totals = (
        "events",
        "steps",
        "cases",
        "cases_without_steps",
        "cases_with_other_events",
        "activities",
        "activities_not_in_model",
        "activities_not_in_log",
        "forms",
        "model_states",
        "shortest_run",
        "conforming",
        "deviating",
    )
    return {
        **{name: wanted[name] for name in totals},
        "cases_with_steps": with_steps,
        "deviating_may_be_incomplete": wanted["deviating_may_be_incomplete"],
        "undetermined": undetermined,
        "undetermined_order": wanted["undetermined_order"],
        "undetermined_limit": wanted["undetermined_limit_form"]
        + wanted["undetermined_limit_result"],
        "other_events": [
            {"lifecycle": lifecycle, "events": events}
            for lifecycle, events in sorted(wanted["other_events"].items())
        ],
        "verdicts": {
            "conforming": count("conforming", "forms_conforming"),
            "deviating": {
                **count("deviating", "forms_deviating"),
                "may_be_incomplete": count(
                    "deviating_may_be_incomplete", "forms_deviating_may_be_incomplete"
                ),
                "cannot_be_completed": {
                    "cases": wanted["deviating"] - wanted["deviating_may_be_incomplete"],
                    "forms": wanted["forms_deviating"]
                    - wanted["forms_deviating_may_be_incomplete"],
                },
            },
            "undetermined": {
                "cases": undetermined,
                "forms": sum(wanted[f"forms_{name}"] for name in reasons),
                "order": count("undetermined_order", "forms_undetermined_order"),
                "limit_form": count("undetermined_limit_form", "forms_undetermined_limit_form"),
                "limit_result": count(
                    "undetermined_limit_result", "forms_undetermined_limit_result"
                ),
            },
        },
        "case_fitness": {
            "conforming": wanted["conforming"],
            "decided": wanted["conforming"] + wanted["deviating"],
            "with_steps": with_steps,
            "at_least": wanted["conforming"],
            "at_most": wanted["conforming"] + undetermined,
        },
        "alignment_fitness": {
            "cost": wanted["alignment_cost"],
            "worst": wanted["alignment_worst"],
            "cases": wanted["aligned_cases"],
            "left_out": {
                "undetermined": undetermined,
                "not_listed": wanted["not_listed_form"] + wanted["not_listed_result"],
            },
        },
        "budgets": {
            "check": {
                **budgets["check"],
                "used": wanted["check_pairs_used"],
                "left_out_form": count("undetermined_limit_form", "forms_undetermined_limit_form"),
                "left_out_result": count(
                    "undetermined_limit_result", "forms_undetermined_limit_result"
                ),
            },
            "alignment": {
                **budgets["alignment"],
                "used": wanted["alignment_size_used"],
                "left_out_form": count("not_listed_form", "forms_not_listed_form"),
                "left_out_result": count("not_listed_result", "forms_not_listed_result"),
            },
        },
    }


@pytest.mark.parametrize("name", log_fixtures())
def test_a_fixture_is_stored_and_answered_as_it_was_computed_by_hand(
    name: str,
    ingestion_settings: Settings,
    sync_engine: Engine,
    import_dataset: Import,  # noqa: F811
) -> None:
    folder = FIXTURES / name
    runs = json.loads((folder / "expected.json").read_text())["runs"]
    datasets: dict[str, uuid.UUID] = {}
    identities: dict[tuple[str, str], str] = {}

    for wanted in runs:
        label = wanted.get("name", wanted["events_file"])
        events = wanted["events_file"]
        if events not in datasets:
            datasets[events] = import_dataset(folder / events, f"{name}-{events}", MAPPING)
        with environment(under_budgets(ingestion_settings, wanted["budgets"]), sync_engine) as env:
            model = import_model(env, (folder / "model.json").read_bytes())
            job_id = request(env, datasets[events], model).json()["id"]
            assert run(env, job_id) in (Outcome.COMPLETED, Outcome.SKIPPED), label
            answer = get_result(env, get_job(env, job_id)["outcome_id"])

        stored = rows(
            sync_engine, "SELECT * FROM conformance_result WHERE id = :id", id=answer["id"]
        )
        columns = wanted["result"]
        assert {key: stored[0][key] for key in columns} == columns, label
        assert stored_rows_of(sync_engine, answer["id"]) == expected_rows(runs, wanted), label
        expected = answered(columns, wanted["budgets"])
        assert {key: answer[key] for key in expected} == expected, label
        assert answer["config"]["check"] == wanted["budgets"]["check"]
        recount(sync_engine, answer["id"])
        identities[events, json.dumps(wanted["budgets"], sort_keys=True)] = answer["id"]

    # Another budget is another result with another ID (AC-6).
    assert len(set(identities.values())) == len(identities)


# --- the generated logs (AC-1, AC-2) ----------------------------------------------------------


@pytest.mark.parametrize(
    ("folder", "model", "conforming", "undetermined"),
    [
        ("itsm-small", "itsm.json", 70, 30),
        ("o2c-small", "o2c.json", 100, 0),
        ("onboarding-small", "onboarding.json", 100, 0),
    ],
)
def test_a_clean_log_has_no_deviating_case(
    env: Env,
    import_dataset: Import,  # noqa: F811
    folder: str,
    model: str,
    conforming: int,
    undetermined: int,
) -> None:
    result = checked(env, imported_log(import_dataset, folder), reference(env, model))

    assert result["cases"] == result["cases_with_steps"] == 100
    assert result["verdicts"]["conforming"]["cases"] == conforming
    assert result["verdicts"]["deviating"]["cases"] == 0
    assert result["verdicts"]["undetermined"]["order"]["cases"] == undetermined
    assert result["verdicts"]["undetermined"]["cases"] == undetermined
    recount(env.engine, result["id"])


@pytest.mark.parametrize("folder", ["itsm-noisy", "o2c-noisy", "onboarding-noisy"])
def test_a_noisy_log_has_the_counts_of_its_hand_verdicts(
    env: Env,
    import_dataset: Import,  # noqa: F811
    folder: str,
) -> None:
    truth = json.loads((SYNTHETIC / folder / "conformance-truth.json").read_text())
    listed = truth["cases"]  # every other case conforms
    deviating = [case for case in listed if case["verdict"] == "deviating"]
    incomplete = sum(1 for case in deviating if case["may_be_incomplete"])
    by_order = sum(1 for case in listed if case["reason"] == "order")
    cases = manifest(SYNTHETIC / folder)["expected"]["cases"]

    result = checked(env, imported_log(import_dataset, folder), reference(env, truth["model"]))

    found = result["verdicts"]
    assert result["cases"] == result["cases_with_steps"] == cases
    assert found["conforming"]["cases"] == cases - len(deviating) - by_order
    assert found["deviating"]["cases"] == len(deviating)
    assert found["deviating"]["may_be_incomplete"]["cases"] == incomplete
    assert found["deviating"]["cannot_be_completed"]["cases"] == len(deviating) - incomplete
    assert found["undetermined"]["order"]["cases"] == by_order
    assert found["undetermined"]["cases"] == by_order
    recount(env.engine, result["id"])


def test_what_the_budgets_used_is_what_the_stored_forms_took(
    env: Env,
    import_dataset: Import,  # noqa: F811
) -> None:
    """With forms that each budget left out, so that both sums have something to leave out."""
    small = {
        "check": {"per_form": 6, "per_result": 40},
        "alignment": {"per_form": 120, "per_result": 600},
    }
    with environment(under_budgets(env.settings, small), env.engine) as other:
        result = checked(
            other, imported_log(import_dataset, "itsm-noisy"), reference(env, "itsm.json")
        )

    assert result["verdicts"]["undetermined"]["limit_form"]["forms"] > 0
    assert result["verdicts"]["undetermined"]["limit_result"]["forms"] > 0
    assert result["budgets"]["alignment"]["left_out_result"]["forms"] > 0
    recount(env.engine, result["id"])


# --- one computation, one checksum (AC-4) -----------------------------------------------------


def test_one_log_in_three_formats_gives_one_checksum(
    env: Env,
    import_dataset: Import,  # noqa: F811
) -> None:
    model = reference(env, "itsm.json")

    results = [
        checked(env, imported_log(import_dataset, "itsm-noisy", suffix), model)
        for suffix in ("csv", "json", "xes")
    ]

    assert len({result["checksum"] for result in results}) == 1
    assert len({result["id"] for result in results}) == 3
    assert len({result["dataset_fingerprint"] for result in results}) == 3


def test_a_recomputed_result_is_the_stored_one_and_a_different_one_fails_the_job(
    env: Env,
    import_dataset: Import,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    dataset = imported_log(import_dataset, "itsm-noisy")
    model = reference(env, "itsm.json")
    first = checked(env, dataset, model)
    stored = stored_rows_of(env.engine, first["id"])
    total = stored_results(env.engine)

    def again() -> str:
        with env.engine.begin() as connection:
            connection.execute(text("DELETE FROM conformance_job"))
        return requested(env, dataset, model)

    job_id = again()  # the same inputs, computed a second time
    assert run(env, job_id) is Outcome.COMPLETED
    assert get_job(env, job_id)["outcome_id"] == first["id"]
    assert get_result(env, first["id"]) == first  # checksum, time of creation and all
    assert stored_results(env.engine) == total

    monkeypatch.setattr(Result, "checksum", lambda _self: "f" * 64)
    job_id = again()
    assert run(env, job_id) is Outcome.FAILED
    assert get_job(env, job_id)["error"] == {
        "code": "checksum_mismatch",
        "detail": FAILURE_TEXTS["checksum_mismatch"],
    }
    assert get_result(env, first["id"]) == first  # nothing overwritten
    assert stored_rows_of(env.engine, first["id"]) == stored
    assert stored_results(env.engine) == total


def test_a_name_with_quotes_commas_and_accents_is_stored_as_it_is(
    env: Env,
    import_dataset: Import,  # noqa: F811
    tmp_path: Path,
) -> None:
    log = tmp_path / "events.csv"
    case_id = 'a,b "c" é'
    activity = 'Say "go", then {wait}\\now'
    quoted = ",".join('"' + value.replace('"', '""') + '"' for value in (case_id, activity))
    log.write_text(
        f"case_id,activity,timestamp,lifecycle\n{quoted},2026-01-01T00:00:00Z,complete\n",
        encoding="utf-8",
    )

    result = checked(env, import_dataset(log, "names", MAPPING), import_model(env, document(
        {"activity": "A"}
    )))  # fmt: skip

    of = {"id": result["id"]}
    cases = rows(env.engine, "SELECT case_id FROM conformance_case WHERE result_id = :id", **of)
    assert cases == [{"case_id": case_id}]
    names = rows(
        env.engine,
        "SELECT activity FROM conformance_activity WHERE result_id = :id ORDER BY number",
        **of,
    )
    assert [row["activity"] for row in names] == ["A", activity]
    deviations = rows(
        env.engine,
        "SELECT case_id, kind, event, before_event, after_event FROM conformance_deviation "
        "WHERE result_id = :id ORDER BY place",
        **of,
    )
    assert {row["case_id"] for row in deviations} == {case_id}
    recount(env.engine, result["id"])


# --- the request ------------------------------------------------------------------------------


@pytest.fixture
def tiny(import_dataset: Import) -> uuid.UUID:  # noqa: F811
    return import_dataset(SYNTHETIC / "itsm-tiny" / "events.csv", "tiny", MAPPING)


def test_a_request_is_a_job_that_identical_requests_share(env: Env, tiny: uuid.UUID) -> None:
    model = reference(env, "itsm.json")

    first = request(env, tiny, model)

    assert first.status_code == 202, first.text
    job = first.json()
    assert first.headers["location"] == f"/api/v1/conformance-jobs/{job['id']}"
    assert (job["status"], job["outcome_id"], job["error"], job["timings"]) == (
        "pending",
        None,
        None,
        None,
    )
    assert (job["dataset_id"], job["model_id"]) == (str(tiny), model)
    assert job["config"] == {
        "steps": "completed_activities",
        "orders": "all_admissible_orders",
        "check": {"per_form": 100_000, "per_result": 10_000_000},
        "alignment": {
            "cost": "unit",
            "order": "synchronous_extra_missing_then_bytes",
            "per_form": 1_000_000,
            "per_result": 20_000_000,
        },
    }
    again = request(env, tiny, model)
    assert (again.status_code, again.json()["id"]) == (202, job["id"])
    assert env.queue.sent == [uuid.UUID(job["id"])]

    assert run(env, job["id"]) is Outcome.COMPLETED
    done = request(env, tiny, model)
    assert (done.status_code, done.json()["id"]) == (200, job["id"])
    assert done.headers["location"] == first.headers["location"]
    assert done.json()["outcome_id"] is not None
    assert done.json()["attempts"] == 1
    assert env.queue.sent == [uuid.UUID(job["id"])]
    assert scalar(env.engine, "SELECT count(*) FROM conformance_job") == 1


def test_concurrent_identical_requests_share_one_job(env: Env, tiny: uuid.UUID) -> None:
    model = uuid.UUID(reference(env, "itsm.json"))
    queue = RecordingQueue()

    async def together() -> list[tuple[uuid.UUID, bool]]:
        engine = create_async_engine(env.settings)
        sessions = create_sessionmaker(engine)

        async def one() -> tuple[uuid.UUID, bool]:
            async with sessions() as session:
                job, created = await service.request_check(
                    session, env.settings, queue, tiny, model
                )
                return job.id, created

        try:
            return list(await asyncio.gather(*(one() for _ in range(5))))
        finally:
            await engine.dispose()

    answers = asyncio.run(together())

    assert len({job_id for job_id, _ in answers}) == 1
    assert sum(created for _, created in answers) == 1
    assert len(queue.sent) == 1
    assert scalar(env.engine, "SELECT count(*) FROM conformance_job") == 1


def test_a_failed_job_does_not_block_a_new_request(env: Env, tiny: uuid.UUID) -> None:
    model = reference(env, "itsm.json")
    first = requested(env, tiny, model)
    limited = env.settings.model_copy(update={"conformance_max_events": 1})
    assert run(env, first, limited) is Outcome.FAILED

    second = requested(env, tiny, model)

    assert second != first
    assert run(env, second) is Outcome.COMPLETED


def test_a_job_that_cannot_be_handed_over_stays_pending(env: Env, tiny: uuid.UUID) -> None:
    class Broken(RecordingQueue):
        def enqueue(self, job_id: uuid.UUID) -> None:
            raise OSError("no broker")

    env.api.client.app.dependency_overrides[get_conformance_queue] = Broken  # type: ignore[attr-defined]
    model = reference(env, "itsm.json")

    response = request(env, tiny, model)

    assert (response.status_code, response.json()["status"]) == (202, "pending")


@pytest.mark.parametrize(
    "body",
    [
        "",
        "not json",
        "[]",
        "{}",
        '{"model_id": "Secret-Activity-Name"}',
        '{"model_id": "00000000-0000-0000-0000-000000000000", "Secret-Activity-Name": 1}',
    ],
    ids=["empty", "not-json", "array", "no-member", "not-a-uuid", "unknown-member"],
)
def test_a_body_that_is_not_the_request_is_refused_without_quoting_it(
    env: Env, tiny: uuid.UUID, body: str
) -> None:
    response = env.api.call("POST", CHECKS, CHECKS.format(dataset_id=tiny), content=body)

    assert response.status_code == 422, response.text
    assert response.json()["type"] == f"{PROBLEM}invalid-conformance-request"
    assert SECRET_ACTIVITY not in response.text


def test_unknown_things_are_not_found(env: Env, tiny: uuid.UUID) -> None:
    model = reference(env, "itsm.json")
    nothing = uuid.UUID(int=0)

    for response, code in (
        (request(env, nothing, model), "dataset-not-found"),
        (request(env, tiny, str(nothing)), "reference-model-not-found"),
        (env.api.call("GET", CHECKS, CHECKS.format(dataset_id=nothing)), "dataset-not-found"),
        (
            env.api.call("GET", OF_MODEL, OF_MODEL.format(model_id=nothing)),
            "reference-model-not-found",
        ),
        (env.api.call("GET", JOB, JOB.format(job_id=nothing)), "conformance-job-not-found"),
        (
            env.api.call("GET", RESULT, RESULT.format(result_id=nothing)),
            "conformance-result-not-found",
        ),
    ):
        assert response.status_code == 404, response.text
        assert response.json()["type"] == f"{PROBLEM}{code}"
    assert scalar(env.engine, "SELECT count(*) FROM conformance_job") == 0


def test_a_dataset_over_the_event_limit_is_refused_with_the_limit(
    ingestion_settings: Settings, sync_engine: Engine, tiny: uuid.UUID
) -> None:
    limited = ingestion_settings.model_copy(update={"conformance_max_events": 23})
    with environment(limited, sync_engine) as env:
        response = request(env, tiny, reference(env, "itsm.json"))

        assert response.status_code == 422
        assert response.json()["type"] == f"{PROBLEM}dataset-too-large"
        assert response.json()["detail"] == "The dataset has 24 events; the limit is 23."
        assert env.queue.sent == []


def test_demo_mode_refuses_the_request_and_serves_what_is_stored(
    env: Env, tiny: uuid.UUID, ingestion_settings: Settings
) -> None:
    model = reference(env, "itsm.json")
    result = checked(env, tiny, model)
    job_id = env.queue.sent[0]
    demo_settings = ingestion_settings.model_copy(update={"mode": Mode.DEMO, "docs_enabled": False})

    with environment(demo_settings, env.engine) as demo:
        refused = request(demo, tiny, model)
        assert refused.status_code == 403
        assert refused.json()["type"] == f"{PROBLEM}demo-read-only"
        assert get_job(demo, str(job_id))["outcome_id"] == result["id"]
        assert get_result(demo, result["id"]) == result
        for path, template in (
            (CHECKS.format(dataset_id=tiny), CHECKS),
            (OF_MODEL.format(model_id=model), OF_MODEL),
        ):
            listed = demo.api.call("GET", template, path)
            assert [item["id"] for item in listed.json()["items"]] == [result["id"]]

    elsewhere = request(env, tiny, model, headers={"origin": "https://evil.example"})
    assert elsewhere.status_code == 403
    assert elsewhere.json()["type"] == f"{PROBLEM}cross-origin-write"


# --- the lease (AC-8) -------------------------------------------------------------------------


def _claimed_by_another(env: Env, job_id: str) -> bool:
    with env.engine.begin() as connection:
        return conformance_jobs.claim(connection, uuid.UUID(job_id), "worker-b", 300) is not None


def _one_form(
    env: Env,
    import_dataset: Import,  # noqa: F811
    tmp_path: Path,
    then: str | None = None,
) -> str:
    """A pending check of one case: six activities of one instant, in parallel in the model, so
    that the check of its one form visits many pairs. With ``then``, the model also asks for
    that activity, which the case lacks: the form deviates, and its search visits many nodes."""
    names = [f"T{number}" for number in range(6)]
    log = tmp_path / "events.csv"
    lines = [f"1,{name},2026-01-01T00:00:00Z,complete" for name in names]
    log.write_text("case_id,activity,timestamp,lifecycle\n" + "\n".join(lines) + "\n")
    block: dict[str, Any] = {"parallel": [{"activity": name} for name in names]}
    if then is not None:
        block = {"sequence": [block, {"activity": then}]}
    model = import_model(env, document(block))
    return requested(env, import_dataset(log, "one-form", MAPPING), model)


@pytest.mark.parametrize("stage", ["check_forms", "align_forms", "one check", "one search"])
def test_a_computation_longer_than_its_lease_keeps_it(
    env: Env,
    import_dataset: Import,  # noqa: F811
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    stage: str,
) -> None:
    """The lease is renewed from inside the engine: between forms, and inside one check or one
    search."""
    if stage == "one check":
        job_id = _one_form(env, import_dataset, tmp_path)
        monkeypatch.setattr(verdicts, "PROGRESS_EVERY", 1)
        patched, pause = "check_forms", 0.05
    elif stage == "one search":
        job_id = _one_form(env, import_dataset, tmp_path, then="End")
        monkeypatch.setattr(alignment_engine, "PROGRESS_EVERY", 1)
        patched, pause = "align_forms", 0.02
    else:
        job_id = requested(
            env, imported_log(import_dataset, "itsm-noisy"), reference(env, "itsm.json")
        )
        patched, pause = stage, 0.1
    short = env.settings.model_copy(update={"conformance_lease_seconds": 1})
    real = getattr(pipeline, patched)
    taken: list[bool] = []
    spent: list[float] = []

    def slow(*arguments: Any, **named: Any) -> Any:
        *inputs, progress = arguments
        started = time.monotonic()

        def at_pace() -> None:
            time.sleep(pause)
            progress()
            taken.append(_claimed_by_another(env, job_id))

        found = real(*inputs, at_pace, **named)
        spent.append(time.monotonic() - started)
        return found

    monkeypatch.setattr(pipeline, patched, slow)

    assert run(env, job_id, short) is Outcome.COMPLETED
    assert spent[0] > short.conformance_lease_seconds, f"{len(taken)} calls of progress"
    assert taken
    assert not any(taken)
    if stage == "one search":  # one form, and a search did run for it
        forms = rows(env.engine, "SELECT verdict, cost FROM conformance_form")
        assert forms == [{"verdict": "deviating", "cost": 1}]


def test_the_lease_is_renewed_between_the_stages(
    env: Env,
    import_dataset: Import,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Each stage starts with a lease that another session sees as later than the one of the
    stage before it."""
    job_id = requested(env, imported_log(import_dataset, "itsm-noisy"), reference(env, "itsm.json"))
    seen: list[datetime] = []

    def watch(owner: Any, name: str) -> None:
        real = getattr(owner, name)

        def stage(*arguments: Any, **named: Any) -> Any:
            seen.append(scalar(env.engine, "SELECT lease_expires_at FROM conformance_job"))
            return real(*arguments, **named)

        monkeypatch.setattr(owner, name, stage)

    for name in ("read_canonical", "forms", "check_forms", "align_forms", "assemble", "violations"):
        watch(pipeline, name)
    watch(Result, "checksum")
    watch(pipeline, "_publish")

    assert run(env, job_id) is Outcome.COMPLETED

    assert len(seen) == 8
    assert all(before < after for before, after in itertools.pairwise(seen)), seen


# --- publication (AC-8) -----------------------------------------------------------------------


def _can_lock(engine: Engine, table: str, row_id: str | uuid.UUID) -> bool:
    """Whether another transaction could take the row for a deletion or a claim at once."""
    statement = text(f"SELECT 1 FROM {table} WHERE id = :id FOR UPDATE NOWAIT")  # noqa: S608
    try:
        with engine.begin() as connection:
            connection.execute(statement, {"id": row_id})
    except OperationalError as error:
        if not isinstance(error.orig, LockNotAvailable):
            raise
        return False
    return True


def _before_publication(monkeypatch: pytest.MonkeyPatch, change: Callable[[], None]) -> None:
    """Make ``change`` after the attempt has read its inputs and before it publishes."""
    real = Result.checksum

    def checksum(self: Result) -> str:
        found = real(self)
        change()
        return found

    monkeypatch.setattr(Result, "checksum", checksum)


def test_publication_holds_the_job_the_dataset_and_the_model(
    env: Env, tiny: uuid.UUID, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Looked at before the first row of the result is written, so that no foreign key has
    locked anything yet."""
    model = reference(env, "itsm.json")
    job_id = requested(env, tiny, model)
    held: tuple[tuple[str, str | uuid.UUID], ...] = (
        ("conformance_job", job_id),
        ("dataset", tiny),
        ("reference_model", model),
    )
    free: list[list[str]] = []
    real = pipeline._publish

    def looking(*arguments: Any) -> None:
        free.append([table for table, row_id in held if _can_lock(env.engine, table, row_id)])
        real(*arguments)

    monkeypatch.setattr(pipeline, "_publish", looking)

    assert run(env, job_id) is Outcome.COMPLETED
    assert free == [[]]


@pytest.mark.parametrize("at", ["the third table", "the completion"])
def test_a_publication_that_fails_halfway_stores_nothing(
    env: Env,
    import_dataset: Import,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
    at: str,
) -> None:
    job_id = requested(env, imported_log(import_dataset, "itsm-noisy"), reference(env, "itsm.json"))
    copied: list[str] = []
    real = pipeline._copy_frame

    def copy(connection: Connection, table: str, frame: Any) -> None:
        if at == "the third table" and len(copied) == 2:
            raise RuntimeError("no third table")
        real(connection, table, frame)
        copied.append(table)

    def no_completion(*_: Any, **__: Any) -> None:
        raise RuntimeError("no completion")

    monkeypatch.setattr(pipeline, "_copy_frame", copy)
    if at == "the completion":
        monkeypatch.setattr(LeasedJobs, "complete", no_completion)

    assert run(env, job_id) is Outcome.FAILED

    assert len(copied) == (2 if at == "the third table" else 4)  # it failed where it was meant to
    assert stored_results(env.engine) == 0
    job = get_job(env, job_id)
    assert (job["status"], job["error"]["code"], job["outcome_id"]) == (
        "failed",
        "internal_error",
        None,
    )


@pytest.mark.parametrize("by", ["worker-b", "worker-a"], ids=["another owner", "a later attempt"])
def test_an_attempt_overtaken_after_its_last_heartbeat_does_not_publish(
    env: Env,
    import_dataset: Import,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
    by: str,
) -> None:
    """The lease is lost when nothing but the publication's own renewal can notice. A later
    attempt may have the same owner name: its number tells it apart."""
    job_id = requested(env, imported_log(import_dataset, "itsm-noisy"), reference(env, "itsm.json"))
    serialized: list[bool] = []
    published: list[bool] = []
    real_heartbeat = ConformancePipeline._heartbeat
    real_publish = pipeline._publish

    def heartbeat(self: ConformancePipeline, job: Any) -> None:
        real_heartbeat(self, job)
        if serialized:  # that was the last one of the attempt
            with env.engine.begin() as connection:
                connection.execute(
                    text("UPDATE conformance_job SET lease_expires_at = now() - interval '1 s'")
                )
                claimed = conformance_jobs.claim(connection, uuid.UUID(job_id), by, 300)
                assert claimed is not None

    def publish(*arguments: Any) -> None:
        published.append(True)
        real_publish(*arguments)

    _before_publication(monkeypatch, lambda: serialized.append(True))
    monkeypatch.setattr(ConformancePipeline, "_heartbeat", heartbeat)
    monkeypatch.setattr(pipeline, "_publish", publish)
    worker = ConformancePipeline(env.engine, env.settings, owner="worker-a")

    assert worker.run(uuid.UUID(job_id)) is Outcome.SKIPPED

    assert published == []  # a stale attempt writes nothing, not even to take it back
    assert stored_results(env.engine) == 0
    job = get_job(env, job_id)
    assert (job["status"], job["attempts"], job["error"]) == ("running", 2, None)


@pytest.mark.parametrize("change", ["deleted", "replaced"])
def test_a_model_that_is_gone_at_publication_ends_the_job(
    env: Env, tiny: uuid.UUID, monkeypatch: pytest.MonkeyPatch, change: str
) -> None:
    """A model cannot be updated, and the API does not delete one that a running job names:
    the rows are changed past both."""
    job_id = requested(env, tiny, reference(env, "itsm.json"))

    def alter() -> None:
        row = _row(env.engine, ReferenceModel)
        with env.engine.begin() as connection:
            connection.execute(text("DELETE FROM reference_model"))
            if change == "replaced":  # the same ID, another content
                connection.execute(insert(ReferenceModel).values(**row | {"checksum": "f" * 64}))

    _before_publication(monkeypatch, alter)

    assert run(env, job_id) is Outcome.FAILED

    assert get_job(env, job_id)["error"] == {
        "code": "model_not_found",
        "detail": FAILURE_TEXTS["model_not_found"],
    }
    assert stored_results(env.engine) == 0


def test_a_dataset_that_the_publication_does_not_find_ends_the_job(
    env: Env, tiny: uuid.UUID, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The lock's answer is a stand-in: a published dataset cannot be unpublished (a trigger),
    and a deletion takes the job with it (below)."""
    job_id = requested(env, tiny, reference(env, "itsm.json"))
    monkeypatch.setattr(
        pipeline,
        "lock_published_dataset",
        lambda *arguments: lock_published_dataset(*arguments) and False,
    )

    assert run(env, job_id) is Outcome.FAILED

    assert get_job(env, job_id)["error"]["code"] == "dataset_not_found"
    assert stored_results(env.engine) == 0


def test_a_dataset_deleted_under_an_attempt_takes_the_job_with_it(
    env: Env, tiny: uuid.UUID, monkeypatch: pytest.MonkeyPatch
) -> None:
    job_id = requested(env, tiny, reference(env, "itsm.json"))

    def delete() -> None:
        with env.engine.begin() as connection:
            connection.execute(text("DELETE FROM dataset"))

    _before_publication(monkeypatch, delete)

    assert run(env, job_id) is Outcome.SKIPPED

    assert stored_results(env.engine) == 0
    assert scalar(env.engine, "SELECT count(*) FROM conformance_job") == 0


# --- a lost lease, at other points ------------------------------------------------------------


@pytest.mark.parametrize("at", ["inside the check", "at a stage boundary"])
def test_an_attempt_that_loses_its_lease_stores_nothing(
    env: Env,
    import_dataset: Import,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
    at: str,
) -> None:
    job_id = requested(env, imported_log(import_dataset, "itsm-noisy"), reference(env, "itsm.json"))

    def steal() -> None:
        with env.engine.begin() as connection:
            connection.execute(update(ConformanceJob).values(lease_owner="worker-b"))

    if at == "inside the check":
        short = env.settings.model_copy(update={"conformance_lease_seconds": 1})
        went_on: list[bool] = []

        def stolen(found: Any, model: Any, budgets: Any, progress: Callable[[], None]) -> Any:
            steal()
            time.sleep(0.5)
            progress()  # the renewal is refused, and the computation ends here
            went_on.append(True)
            return check_forms(found, model, budgets, progress)

        monkeypatch.setattr(pipeline, "check_forms", stolen)
        assert run(env, job_id, short) is Outcome.SKIPPED
        assert went_on == []
    else:  # the heartbeat that follows the serialization notices it
        _before_publication(monkeypatch, steal)
        assert run(env, job_id) is Outcome.SKIPPED

    assert stored_results(env.engine) == 0
    job = get_job(env, job_id)
    assert (job["status"], job["error"]) == ("running", None)


def test_an_attempt_that_another_has_overtaken_writes_nothing(env: Env, tiny: uuid.UUID) -> None:
    job_id = uuid.UUID(requested(env, tiny, reference(env, "itsm.json")))
    first = ConformancePipeline(env.engine, env.settings, owner="worker-a")
    with env.engine.begin() as connection:
        stale = conformance_jobs.claim(connection, job_id, "worker-a", 300)
        assert stale is not None
        connection.execute(
            text("UPDATE conformance_job SET lease_expires_at = now() - interval '1 second'")
        )
    assert run(env, job_id) is Outcome.COMPLETED
    before = rows(env.engine, "SELECT * FROM conformance_job")
    total = stored_results(env.engine)

    with pytest.raises(LeaseLostError):
        first._process(stale)

    assert rows(env.engine, "SELECT * FROM conformance_job") == before
    assert stored_results(env.engine) == total


def test_two_workers_given_one_job_publish_one_result(env: Env, tiny: uuid.UUID) -> None:
    job_id = requested(env, tiny, reference(env, "itsm.json"))

    with ThreadPoolExecutor(max_workers=2) as pool:
        outcomes = list(pool.map(lambda _: run(env, job_id), range(2)))

    assert outcomes.count(Outcome.COMPLETED) == 1
    assert set(outcomes) - {Outcome.COMPLETED} <= {Outcome.BUSY, Outcome.SKIPPED}
    assert scalar(env.engine, "SELECT count(*) FROM conformance_result") == 1


# --- job failures ------------------------------------------------------------------------------


class _Recorder(logging.Handler):
    def __init__(self) -> None:
        super().__init__(level=logging.DEBUG)
        self.seen: list[str] = []

    def emit(self, record: logging.LogRecord) -> None:
        self.seen.append(str(record.msg))


@pytest.fixture
def logged(ingestion_settings: Settings) -> Iterator[list[str]]:
    configure_logging(level="INFO", log_format=ingestion_settings.log_format)
    recorder = _Recorder()
    target = logging.getLogger("pulse.conformance")
    target.addHandler(recorder)
    yield recorder.seen
    target.removeHandler(recorder)


def _secret_check(env: Env, import_dataset: Import, tmp_path: Path) -> str:  # noqa: F811
    log = tmp_path / "events.csv"
    log.write_text(
        "case_id,activity,timestamp,lifecycle\n"
        f"{SECRET_CASE},{SECRET_ACTIVITY},2026-01-01T00:00:00Z,complete\n"
    )
    model = import_model(env, document({"activity": f"{SECRET_ACTIVITY}-of-the-model"}))
    return requested(env, import_dataset(log, "secret", MAPPING), model)


def _breaks(code: str, env: Env, monkeypatch: pytest.MonkeyPatch) -> Settings:
    """Make the next attempt end with this code; the settings it runs under."""
    settings = env.settings

    def change(statement: str) -> None:
        with env.engine.begin() as connection:
            connection.execute(text(statement))

    def read_as(**changes: Any) -> None:
        """The worker reads an identity that differs from the stored one in ``changes``."""

        def read(connection: Connection, dataset_id: uuid.UUID) -> DatasetIdentity:
            found = read_dataset_identity(connection, dataset_id)
            assert found is not None
            return replace(found, **changes)

        monkeypatch.setattr(pipeline, "read_dataset_identity", read)

    if code == "dataset_not_found":
        monkeypatch.setattr(pipeline, "read_dataset_identity", lambda *_: None)
    elif code == "dataset_changed":
        read_as(parser_version="other")
    elif code == "invariant_violation":  # the count of cases is not in the fingerprint
        read_as(case_count=2)
    elif code == "too_many_events":
        settings = settings.model_copy(update={"conformance_max_events": 0})
    elif code == "too_many_deviations":  # the one case has an extra and a missing step
        settings = settings.model_copy(update={"conformance_max_deviation_rows": 1})
    elif code == "model_not_found":  # a job whose model is gone
        change("DELETE FROM reference_model")
    else:
        change("UPDATE conformance_job SET algorithm_version = '0.9.0'")
    return settings


@pytest.mark.parametrize(
    "code",
    [
        "dataset_not_found",
        "dataset_changed",
        "too_many_events",
        "too_many_deviations",
        "model_not_found",
        "algorithm_version_mismatch",
        "invariant_violation",
    ],
)
def test_a_failed_job_stores_the_fixed_text_of_its_code_and_nothing_else(
    env: Env,
    import_dataset: Import,  # noqa: F811
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    logged: list[str],
    code: str,
) -> None:
    job_id = _secret_check(env, import_dataset, tmp_path)

    settings = _breaks(code, env, monkeypatch)

    assert run(env, job_id, settings) is Outcome.FAILED
    job = get_job(env, job_id)
    assert (job["status"], job["error"], job["outcome_id"]) == (
        "failed",
        {"code": code, "detail": FAILURE_TEXTS[code]},
        None,
    )
    assert stored_results(env.engine) == 0
    written = json.dumps(rows(env.engine, "SELECT * FROM conformance_job"), default=str)
    for secret in (SECRET_ACTIVITY, SECRET_CASE):
        assert secret not in written
        assert not any(secret in line for line in logged)
    assert any("conformance.failed" in line for line in logged)


def _five_deviation_rows(env: Env, import_dataset: Import, tmp_path: Path) -> str:  # noqa: F811
    """A pending check whose result has five deviation rows, against a model of two activities
    in sequence. Two cases have the first one only, so each misses the second: 2 rows. One case
    has another activity, which is extra, and misses both: 3 rows."""
    log = tmp_path / "events.csv"
    cases = {
        f"{SECRET_CASE}-1": SECRET_ACTIVITY,
        f"{SECRET_CASE}-2": SECRET_ACTIVITY,
        f"{SECRET_CASE}-3": f"{SECRET_ACTIVITY}-of-no-model",
    }
    lines = [f"{case},{name},2026-01-01T00:00:00Z,complete" for case, name in cases.items()]
    log.write_text("case_id,activity,timestamp,lifecycle\n" + "\n".join(lines) + "\n")
    sequence = [{"activity": SECRET_ACTIVITY}, {"activity": f"{SECRET_ACTIVITY}-that-follows"}]
    model = import_model(env, document({"sequence": sequence}))
    return requested(env, import_dataset(log, "five-rows", MAPPING), model)


def test_a_check_with_one_deviation_row_above_the_limit_ends_at_its_first_attempt(
    env: Env,
    import_dataset: Import,  # noqa: F811
    tmp_path: Path,
    logged: list[str],
) -> None:
    job_id = _five_deviation_rows(env, import_dataset, tmp_path)
    limited = env.settings.model_copy(update={"conformance_max_deviation_rows": 4})

    assert run(env, job_id, limited) is Outcome.FAILED

    job = get_job(env, job_id)
    assert (job["status"], job["attempts"], job["outcome_id"]) == ("failed", 1, None)
    assert job["error"] == {
        "code": "too_many_deviations",
        "detail": "the result would have more deviations than the limit of a check",
    }
    for table in TABLES:
        assert scalar(env.engine, f"SELECT count(*) FROM {table}") == 0, table  # noqa: S608
    # The same input would pass the limit again, so nothing takes the job up a second time.
    assert run(env, job_id, limited) is Outcome.SKIPPED
    assert get_job(env, job_id)["attempts"] == 1

    refusals = [line for line in logged if "conformance.too_many_deviations" in line]
    assert len(refusals) == 1
    for part in (job_id, "'rows': 5", "'limit': 4"):
        assert part in refusals[0]
    for secret in (SECRET_ACTIVITY, SECRET_CASE):
        assert not any(secret in line for line in logged)


def test_a_check_with_exactly_the_limit_of_deviation_rows_is_published(
    env: Env,
    import_dataset: Import,  # noqa: F811
    tmp_path: Path,
) -> None:
    job_id = _five_deviation_rows(env, import_dataset, tmp_path)
    limited = env.settings.model_copy(update={"conformance_max_deviation_rows": 5})

    assert run(env, job_id, limited) is Outcome.COMPLETED

    assert scalar(env.engine, "SELECT count(*) FROM conformance_deviation") == 5
    recount(env.engine, get_job(env, job_id)["outcome_id"])


def test_budgets_that_are_not_those_of_the_request_end_the_job(env: Env, tiny: uuid.UUID) -> None:
    job_id = requested(env, tiny, reference(env, "itsm.json"))
    config = identity.budgets_of_settings(env.settings).config()
    config["check"]["per_form"] = 7
    with env.engine.begin() as connection:
        connection.execute(update(ConformanceJob).values(config=config))

    assert run(env, job_id) is Outcome.FAILED

    assert get_job(env, job_id)["error"]["code"] == "algorithm_version_mismatch"


def test_an_invariant_that_does_not_hold_stores_nothing(
    env: Env, tiny: uuid.UUID, monkeypatch: pytest.MonkeyPatch, logged: list[str]
) -> None:
    job_id = requested(env, tiny, reference(env, "itsm.json"))
    monkeypatch.setattr(pipeline, "violations", lambda *_, **__: ["a count differs: 1 and 2"])

    assert run(env, job_id) is Outcome.FAILED

    assert get_job(env, job_id)["error"]["code"] == "invariant_violation"
    assert stored_results(env.engine) == 0
    assert any("a count differs: 1 and 2" in line for line in logged)


# --- stored results ----------------------------------------------------------------------------


def test_a_result_and_its_tables_cannot_be_changed(
    env: Env,
    import_dataset: Import,  # noqa: F811
) -> None:
    # A noisy log: every one of the five tables has rows, the deviations included.
    checked(env, imported_log(import_dataset, "itsm-noisy"), reference(env, "itsm.json"))

    for table in TABLES:
        assert scalar(env.engine, f"SELECT count(*) FROM {table}") > 0, table  # noqa: S608
        key = "id" if table == "conformance_result" else "result_id"
        with pytest.raises(IntegrityError, match="immutable"), env.engine.begin() as connection:
            connection.execute(text(f"UPDATE {table} SET {key} = {key}"))  # noqa: S608


def _row(engine: Engine, table: type[Any], *where: Any) -> dict[str, Any]:
    with engine.connect() as connection:
        found = connection.execute(select(table.__table__).where(*where).limit(1)).one()
    return dict(found._mapping)


def _refused(engine: Engine, table: type[Any], row: dict[str, Any], constraint: str) -> None:
    with pytest.raises(IntegrityError, match=constraint), engine.begin() as connection:
        connection.execute(insert(table.__table__).values(**row))


def test_the_tables_refuse_rows_that_contradict_themselves(
    env: Env,
    import_dataset: Import,  # noqa: F811
) -> None:
    folder = FIXTURES / "budget-two-orders"
    dataset = import_dataset(folder / "events.csv", "two-orders", MAPPING)
    checked(env, dataset, import_model(env, (folder / "model.json").read_bytes()))
    engine = env.engine

    result = _row(engine, ConformanceResult)
    fresh = result | {"id": uuid.uuid4(), "cache_key": "a" * 64}
    for constraint, changed in (
        ("verdicts", {"conforming": result["conforming"] + 1}),
        ("incomplete", {"deviating_may_be_incomplete": result["deviating"] + 1}),
        ("not_listed", {"not_listed_form": result["deviating"] + 1}),
        ("form_verdicts", {"forms_conforming": result["forms_conforming"] + 1}),
        ("form_incomplete", {"forms_deviating_may_be_incomplete": result["forms_deviating"] + 1}),
        ("form_not_listed", {"forms_not_listed_form": result["forms_deviating"] + 1}),
        ("alignment_cost", {"alignment_cost": result["alignment_worst"] + 1}),
    ):
        _refused(engine, ConformanceResult, fresh | changed, f"ck_conformance_result_{constraint}")
    _refused(
        engine,
        ConformanceResult,
        result | {"id": uuid.uuid4()},
        "uq_conformance_result_cache_key",
    )

    number = ConformanceForm.number
    conforming = _row(engine, ConformanceForm, number == 1) | {"number": 100}
    deviating = _row(engine, ConformanceForm, number == 2) | {"number": 100}
    undetermined = _row(engine, ConformanceForm, number == 3) | {"number": 100}
    unlisted = deviating | {
        "cost": None,
        "move_kinds": None,
        "move_activities": None,
        "not_listed": "x",
    }
    for constraint, row in (
        ("verdict", conforming | {"verdict": "x"}),
        ("reason", undetermined | {"reason": "x"}),
        ("limit_scope", undetermined | {"reason": "limit", "limit_scope": "x", "pairs": None}),
        ("not_listed", unlisted),
        ("reason_set", conforming | {"reason": "order"}),
        ("limit_scope_set", undetermined | {"limit_scope": "form"}),
        ("mark_set", conforming | {"may_be_incomplete": False}),
        ("pairs_set", conforming | {"pairs": 1}),
        ("cost_of_deviating", deviating | {"cost": 0}),
        ("move_kinds_set", deviating | {"move_kinds": None}),
        ("move_activities_set", deviating | {"move_activities": None}),
        ("moves", deviating | {"move_kinds": [0]}),
        ("not_listed_set", conforming | {"not_listed": "form"}),
    ):
        # The name is followed by a quote: ``reason`` must not be met by ``reason_set``.
        _refused(engine, ConformanceForm, row, f'ck_conformance_form_{constraint}"')

    case = _row(engine, ConformanceCase) | {"case_id": "another", "form_number": None}
    _refused(engine, ConformanceCase, case, "ck_conformance_case_verdict_set")
    missing = _row(engine, ConformanceDeviation, ConformanceDeviation.kind == "missing")
    missing |= {"place": 100}
    _refused(engine, ConformanceDeviation, missing | {"kind": "x"}, "ck_conformance_deviation_kind")
    _refused(
        engine, ConformanceDeviation, missing | {"event": 1}, "ck_conformance_deviation_event_set"
    )
    activity = _row(engine, ConformanceActivity) | {"number": 100}
    _refused(engine, ConformanceActivity, activity, "uq_conformance_activity_activity")

    job = _row(engine, ConformanceJob) | {"id": uuid.uuid4()}
    _refused(engine, ConformanceJob, job, "uq_conformance_job_live_cache_key")
    with pytest.raises(IntegrityError, match="conformance_status"), engine.begin() as connection:
        connection.execute(text("UPDATE conformance_job SET status = 'x'"))
    with engine.begin() as connection:  # a failed job leaves its key free
        connection.execute(insert(ConformanceJob).values(**job | {"status": "failed"}))
    with pytest.raises(IntegrityError, match="conformance_result"), engine.begin() as connection:
        connection.execute(text("DELETE FROM reference_model"))


def test_a_result_of_an_older_version_stays_beside_the_new_one(
    env: Env, tiny: uuid.UUID, monkeypatch: pytest.MonkeyPatch
) -> None:
    model = reference(env, "itsm.json")
    old = checked(env, tiny, model)
    assert old["current"] is True

    for module in (identity, pipeline, service):
        monkeypatch.setattr(module, "ALGORITHM_VERSION", "1.1.0")
    new = checked(env, tiny, model)

    assert new["id"] != old["id"]
    assert (new["current"], new["algorithm_version"]) == (True, "1.1.0")
    kept = get_result(env, old["id"])
    assert (kept["current"], kept["checksum"]) == (False, old["checksum"])
    listed = env.api.call("GET", CHECKS, CHECKS.format(dataset_id=tiny)).json()["items"]
    assert [(item["id"], item["current"]) for item in listed] == [
        (new["id"], True),
        (old["id"], False),
    ]


def test_results_and_jobs_leave_with_their_dataset_and_then_the_model_can(
    env: Env, tiny: uuid.UUID
) -> None:
    model = reference(env, "itsm.json")
    result = checked(env, tiny, model)
    path = MODELS + "/{model_id}"
    refused = env.api.call("DELETE", path, path.format(model_id=model))
    assert refused.status_code == 409
    assert (refused.json()["results"], refused.json()["live_jobs"]) == (1, 0)

    assert env.api.client.delete(f"/api/v1/datasets/{tiny}").status_code == 204

    assert stored_results(env.engine) == 0
    assert scalar(env.engine, "SELECT count(*) FROM conformance_job") == 0
    assert env.api.call("GET", RESULT, RESULT.format(result_id=result["id"])).status_code == 404
    assert env.api.call("DELETE", path, path.format(model_id=model)).status_code == 204


def test_a_model_that_only_a_failed_job_names_can_be_deleted(env: Env, tiny: uuid.UUID) -> None:
    model = reference(env, "itsm.json")
    job_id = requested(env, tiny, model)
    limited = env.settings.model_copy(update={"conformance_max_events": 1})
    assert run(env, job_id, limited) is Outcome.FAILED
    path = MODELS + "/{model_id}"

    assert env.api.call("DELETE", path, path.format(model_id=model)).status_code == 204

    assert get_job(env, job_id)["model_id"] == model  # the failed job stays readable


# --- a request and a deletion (R-3) -----------------------------------------------------------


@pytest.mark.parametrize(("ending", "status"), [("commit", 404), ("rollback", 202)])
def test_a_request_whose_dataset_is_deleted_after_it_was_read_is_not_found(
    env: Env, tiny: uuid.UUID, ending: str, status: int
) -> None:
    """The deletion is not committed when the request reads the dataset, and holds its row when
    the request inserts the job."""
    model = reference(env, "itsm.json")

    with ThreadPoolExecutor(max_workers=1) as pool, env.engine.connect() as deletion:
        backend = deletion.execute(text("SELECT pg_backend_pid()")).scalar_one()
        deletion.execute(text("DELETE FROM dataset"))
        pending = pool.submit(request, env, tiny, model)
        _until_a_session_waits_for(env.engine, backend, pending)
        getattr(deletion, ending)()
        response = pending.result(timeout=30)

    assert response.status_code == status, response.text
    if status == 404:
        assert response.json()["type"] == f"{PROBLEM}dataset-not-found"
        assert env.queue.sent == []
    assert scalar(env.engine, "SELECT count(*) FROM conformance_job") == (status == 202)


@pytest.mark.parametrize(("ending", "status"), [("commit", 404), ("rollback", 202)])
def test_a_request_waits_for_a_deletion_that_holds_the_model(
    env: Env, tiny: uuid.UUID, ending: str, status: int
) -> None:
    model = reference(env, "itsm.json")

    with ThreadPoolExecutor(max_workers=1) as pool, env.engine.connect() as deletion:
        backend = deletion.execute(text("SELECT pg_backend_pid()")).scalar_one()
        deletion.execute(text("SELECT 1 FROM reference_model FOR UPDATE"))  # as a deletion does
        deletion.execute(text("DELETE FROM reference_model"))
        pending = pool.submit(request, env, tiny, model)
        _until_a_session_waits_for(env.engine, backend, pending)
        getattr(deletion, ending)()
        response = pending.result(timeout=30)

    assert response.status_code == status, response.text
    assert scalar(env.engine, "SELECT count(*) FROM conformance_job") == (status == 202)


def test_a_deletion_waits_for_a_request_that_holds_the_model_and_is_then_refused(
    env: Env, tiny: uuid.UUID
) -> None:
    """The request is held inside its transaction, after it has locked the model: its insert
    waits for another one of the same key."""
    model = reference(env, "itsm.json")
    requested(env, tiny, model)
    job = _row(env.engine, ConformanceJob)
    with env.engine.begin() as connection:
        connection.execute(text("DELETE FROM conformance_job"))
    path = MODELS + "/{model_id}"

    with ThreadPoolExecutor(max_workers=2) as pool, env.engine.connect() as other:
        backend = other.execute(text("SELECT pg_backend_pid()")).scalar_one()
        other.execute(insert(ConformanceJob).values(**job | {"id": uuid.uuid4()}))
        asking = pool.submit(request, env, tiny, model)
        _until_a_session_waits_for(env.engine, backend, asking)
        holder = scalar(
            env.engine,
            "SELECT pid FROM pg_stat_activity WHERE :backend = ANY(pg_blocking_pids(pid))",
            backend=backend,
        )
        deleting = pool.submit(env.api.call, "DELETE", path, path.format(model_id=model))
        _until_a_session_waits_for(env.engine, holder, deleting)
        other.rollback()
        asked, deleted = asking.result(timeout=30), deleting.result(timeout=30)

    assert asked.status_code == 202, asked.text
    assert deleted.status_code == 409, deleted.text
    assert (deleted.json()["results"], deleted.json()["live_jobs"]) == (0, 1)


# --- the two lists ----------------------------------------------------------------------------


def _three_results(env: Env, tiny: uuid.UUID) -> tuple[str, list[str]]:
    """Three results of one dataset against one model, oldest first: three budgets."""
    model = reference(env, "itsm.json")
    made = []
    for per_form in (100_000, 99_999, 99_998):
        budgets = {
            "check": {"per_form": per_form, "per_result": 10_000_000},
            "alignment": {"per_form": 1_000_000, "per_result": 20_000_000},
        }
        with environment(under_budgets(env.settings, budgets), env.engine) as other:
            made.append(checked(other, tiny, model)["id"])
    return model, made


def _walk(env: Env, template: str, path: str) -> list[str]:
    seen: list[str] = []
    params: dict[str, Any] = {"limit": 1}
    while True:
        response = env.api.call("GET", template, path, params=params)
        assert response.status_code == 200, response.text
        page = response.json()
        seen += [item["id"] for item in page["items"]]
        if page["next_cursor"] is None:
            return seen
        params["cursor"] = page["next_cursor"]


def test_the_two_lists_are_newest_first_and_total(env: Env, tiny: uuid.UUID) -> None:
    model, made = _three_results(env, tiny)
    of_dataset = CHECKS.format(dataset_id=tiny)
    of_model = OF_MODEL.format(model_id=model)

    assert _walk(env, CHECKS, of_dataset) == made[::-1]
    assert _walk(env, OF_MODEL, of_model) == made[::-1]
    summary = env.api.call("GET", CHECKS, of_dataset).json()["items"][0]
    full = get_result(env, made[-1])
    assert summary == {key: full[key] for key in summary}
    assert summary["model"] == {"id": model, "name": "Incident management"}

    # Results of one instant are listed by ID, and none is left out.
    row = _row(env.engine, ConformanceResult)
    with env.engine.begin() as connection:
        for number in range(3):
            connection.execute(
                insert(ConformanceResult).values(
                    **row | {"id": uuid.UUID(int=number + 1), "cache_key": f"{number:064d}"}
                )
            )
    same = [str(uuid.UUID(int=number + 1)) for number in range(3)] + [str(row["id"])]
    walked = _walk(env, CHECKS, of_dataset)
    assert [found for found in walked if found in same] == sorted(same, reverse=True)
    assert len(walked) == len(set(walked)) == 6


def test_a_cursor_that_a_list_did_not_issue_is_refused(env: Env, tiny: uuid.UUID) -> None:
    model, _ = _three_results(env, tiny)
    of_dataset = CHECKS.format(dataset_id=tiny)
    of_model = OF_MODEL.format(model_id=model)
    foreign = env.api.call("GET", CHECKS, of_dataset, params={"limit": 1}).json()["next_cursor"]
    scope = cursor_scope("conformance-results-of-dataset/1", tiny)
    refused = [
        (of_model, OF_MODEL, foreign, "cursor-mismatch"),
        (of_dataset, CHECKS, "not-a-cursor", "invalid-cursor"),
        (of_dataset, CHECKS, encode_cursor(["x", "y"], scope=scope), "invalid-cursor"),
        (of_dataset, CHECKS, encode_cursor(["2026-01-01T00:00:00"], scope=scope), "invalid-cursor"),
        (
            of_dataset,
            CHECKS,
            encode_cursor(["2026-01-01T00:00:00+00:00", 5], scope=scope),
            "invalid-cursor",
        ),
    ]

    for path, template, cursor, code in refused:
        response = env.api.call("GET", template, path, params={"cursor": cursor})
        assert response.status_code == 400, (code, response.text)
        assert response.json()["type"] == f"{PROBLEM}{code}"


def test_a_list_that_takes_too_long_is_stopped(
    ingestion_settings: Settings, sync_engine: Engine, tiny: uuid.UUID
) -> None:
    impatient = ingestion_settings.model_copy(update={"provenance_timeout_ms": 200})
    with environment(impatient, sync_engine) as env:
        model = reference(env, "itsm.json")
        lists = (
            (CHECKS, CHECKS.format(dataset_id=tiny)),
            (OF_MODEL, OF_MODEL.format(model_id=model)),
        )
        for template, path in lists:
            with sync_engine.connect() as other:
                other.execute(text("LOCK TABLE conformance_result IN ACCESS EXCLUSIVE MODE"))

                response = env.api.call("GET", template, path)

                other.rollback()
            assert response.status_code == 503, response.text
            assert response.json()["type"] == f"{PROBLEM}provenance-timeout"


# --- the answers that the interface tests read -------------------------------------------------


def _fixed(value: Any, names: dict[str, str], key: str | None = None) -> Any:
    """What changes from run to run, replaced by fixed values. ``names`` gives each ID of this
    run the same fixed ID wherever it stands. A model's ID and a result's checksum follow from
    their content and stay."""
    replaced: dict[str, Any] = {
        "created_at": "2026-01-01T00:00:00Z",
        "started_at": "2026-01-01T00:00:01Z",
        "finished_at": "2026-01-01T00:00:02Z",
        "dataset_fingerprint": "0" * 64,
        "library_versions": {"pulse": "0.0.0", "python": "3.12.0", "polars": "1.0.0"},
        "request_id": "request",
        "next_cursor": "cursor",
    }
    if value is None:
        return None
    if key in replaced:
        return replaced[key]
    if key == "timings":
        return dict.fromkeys(value, 1)
    if isinstance(value, dict):
        return {k: _fixed(v, names, k) for k, v in value.items()}
    if isinstance(value, list):
        return [_fixed(item, names, key) for item in value]
    return names.get(value, value) if isinstance(value, str) else value


def test_the_recorded_answers_of_a_check_are_what_the_api_gives(
    env: Env,
    import_dataset: Import,  # noqa: F811
) -> None:
    """On a difference the new answers are written to ``dist/conformance-responses/`` for the
    engineer to review and copy."""
    dataset = imported_log(import_dataset, "itsm-noisy")
    model = reference(env, "itsm.json")
    pending = request(env, dataset, model).json()
    assert run(env, pending["id"]) is Outcome.COMPLETED
    completed = get_job(env, pending["id"])
    result = get_result(env, completed["outcome_id"])
    small = {
        "check": {"per_form": 6, "per_result": 40},
        "alignment": {"per_form": 120, "per_result": 600},
    }
    with environment(under_budgets(env.settings, small), env.engine) as other:
        limited = checked(other, dataset, model)
        limited_job = str(other.queue.sent[0])
    impossible = env.settings.model_copy(update={"conformance_max_events": 1})
    with environment(under_budgets(env.settings, small | {
        "check": {"per_form": 5, "per_result": 40}
    }), env.engine) as other:  # fmt: skip
        failing = requested(other, dataset, model)
        assert run(other, failing, impossible) is Outcome.FAILED
    path = CHECKS.format(dataset_id=dataset)
    answers = {
        "job-pending": pending,
        "job-completed": completed,
        "job-failed": get_job(env, failing),
        "result": result,
        "result-limited": limited,
        "results-of-dataset": env.api.call("GET", CHECKS, path, params={"limit": 1}).json(),
        "results-of-model": env.api.call("GET", OF_MODEL, OF_MODEL.format(model_id=model)).json(),
    }
    names = {
        str(dataset): "00000000-0000-4000-8000-000000000001",
        pending["id"]: "00000000-0000-4000-8000-000000000002",
        limited_job: "00000000-0000-4000-8000-000000000003",
        failing: "00000000-0000-4000-8000-000000000004",
        result["id"]: "00000000-0000-4000-8000-000000000005",
        limited["id"]: "00000000-0000-4000-8000-000000000006",
    }
    # The limited result is one with something left out, or it shows nothing.
    assert limited["verdicts"]["undetermined"]["limit_result"]["cases"] > 0
    assert limited["verdicts"]["deviating"]["cases"] > 0

    _compare_recorded(answers, names)


def _compare_recorded(answers: dict[str, Any], names: dict[str, str]) -> None:
    """Fail with the names of the answers that differ from the recorded ones, after writing the
    new ones."""
    differing = []
    for name, answer in answers.items():
        found = _fixed(answer, names)
        recorded = RECORDED / f"{name}.json"
        if not recorded.exists() or json.loads(recorded.read_text()) != found:
            WRITTEN_HERE.mkdir(parents=True, exist_ok=True)
            (WRITTEN_HERE / f"{name}.json").write_text(
                json.dumps(found, indent=2, ensure_ascii=False) + "\n"
            )
            differing.append(name)
    assert differing == []


# A log with each population that a result counts beside its verdicts, under a model of Open,
# Work, an optional Escalate and Close: case 2 has an activity that the model does not name
# (Review) and an event that is not a step, case 3 has no step, and no case has Escalate.
_POPULATIONS_LOG = """case_id,activity,timestamp,lifecycle
1,Open,2026-01-01T09:00:00Z,complete
1,Work,2026-01-01T10:00:00Z,complete
1,Close,2026-01-01T11:00:00Z,complete
2,Open,2026-01-02T09:00:00Z,complete
2,Work,2026-01-02T09:30:00Z,start
2,Work,2026-01-02T10:00:00Z,complete
2,Review,2026-01-02T10:30:00Z,complete
2,Close,2026-01-02T11:00:00Z,complete
3,Open,2026-01-03T09:00:00Z,schedule
"""


def test_the_recorded_answers_of_other_outcomes_are_what_the_api_gives(
    env: Env,
    import_dataset: Import,  # noqa: F811
    tmp_path: Path,
    tiny: uuid.UUID,
) -> None:
    """A result with no decided case, one with no undetermined case, one with every population,
    and a model that a result or a live job keeps from deletion."""
    folder = FIXTURES / "empty-populations"
    undecided_log = import_dataset(folder / "events.csv", "undecided", MAPPING)
    undecided = checked(env, undecided_log, import_model(env, (folder / "model.json").read_bytes()))
    clean = imported_log(import_dataset, "o2c-small")
    decided = checked(env, clean, reference(env, "o2c.json"))
    log = tmp_path / "events.csv"
    log.write_text(_POPULATIONS_LOG)
    populated = import_dataset(log, "populations", MAPPING)
    model = import_model(env, document({"sequence": [
        {"activity": "Open"}, {"activity": "Work"},
        {"optional": {"activity": "Escalate"}}, {"activity": "Close"},
    ]}, "Open, work, close"))  # fmt: skip
    populations = checked(env, populated, model)

    named = reference(env, "itsm.json")
    checked(env, tiny, named)
    waiting = reference(env, "onboarding.json")
    requested(env, tiny, waiting)  # nothing runs it: the job stays pending
    path = MODELS + "/{model_id}"

    def shown(model_id: str) -> Any:
        return env.api.call("GET", path, path.format(model_id=model_id)).json()

    def refused(model_id: str) -> Any:
        response = env.api.call("DELETE", path, path.format(model_id=model_id))
        assert response.status_code == 409, response.text
        return response.json()

    answers = {
        "result-undecided": undecided,
        "result-all-decided": decided,
        "result-populations": populations,
        "model-with-result": shown(named),
        "model-with-live-job": shown(waiting),
        "delete-refused-result": refused(named),
        "delete-refused-live-job": refused(waiting),
    }

    # Each answer is what its name says, counted by hand from its log.
    assert (undecided["conforming"], undecided["deviating"]) == (0, 0)
    assert (undecided["undetermined"], undecided["cases_with_steps"]) == (1, 1)
    assert (decided["conforming"], decided["undetermined"]) == (100, 0)
    counted = ("cases", "cases_without_steps", "events", "steps", "conforming", "deviating")
    assert [populations[name] for name in counted] == [3, 1, 9, 7, 1, 1]
    assert populations["activities_not_in_model"] == populations["activities_not_in_log"] == 1
    others = {item["lifecycle"]: item["events"] for item in populations["other_events"]}
    assert others == {"schedule": 1, "start": 1}
    for name, usage in (("result", (1, 0)), ("live-job", (0, 1))):
        kept = answers[f"model-with-{name}"]
        assert (kept["results"], kept["live_jobs"], kept["deletable"]) == (*usage, False)

    _compare_recorded(
        answers,
        {
            str(undecided_log): "00000000-0000-4000-8000-000000000011",
            str(clean): "00000000-0000-4000-8000-000000000012",
            str(populated): "00000000-0000-4000-8000-000000000013",
            undecided["id"]: "00000000-0000-4000-8000-000000000014",
            decided["id"]: "00000000-0000-4000-8000-000000000015",
            populations["id"]: "00000000-0000-4000-8000-000000000016",
        },
    )


def test_the_recorded_answers_of_results_with_cases_left_unlisted_are_what_the_api_gives(
    env: Env,
    import_dataset: Import,  # noqa: F811
) -> None:
    """The limit of one alignment alone, both limits, and nobody aligned. A size is the model's
    states times the form's points: under 60 a form of the ITSM model has at most five steps."""
    check = {"per_form": 100_000, "per_result": 10_000_000}
    noisy = imported_log(import_dataset, "itsm-noisy")
    itsm = (REFERENCE_MODELS / "itsm.json").read_bytes()
    unlisted = FIXTURES / "deviating-unlisted"
    alone = import_dataset(unlisted / "events.csv", "unlisted", MAPPING)
    runs = {
        "result-not-listed-form": (noisy, itsm, {"per_form": 60, "per_result": 20_000_000}),
        "result-not-listed-both": (noisy, itsm, {"per_form": 60, "per_result": 150}),
        "result-nobody-aligned": (
            alone,
            (unlisted / "model.json").read_bytes(),
            {"per_form": 5, "per_result": 5},
        ),
    }
    answers: dict[str, Any] = {}
    for name, (dataset, body, alignment) in runs.items():
        budgets = {"check": check, "alignment": alignment}
        with environment(under_budgets(env.settings, budgets), env.engine) as other:
            answers[name] = checked(other, dataset, import_model(other, body))

    one, both, nobody = (answers[name] for name in runs)
    assert one["budgets"]["alignment"]["left_out_form"]["cases"] > 0
    assert one["budgets"]["alignment"]["left_out_result"]["cases"] == 0
    assert one["alignment_fitness"]["cases"] > 0
    assert both["budgets"]["alignment"]["left_out_form"]["cases"] > 0
    assert both["budgets"]["alignment"]["left_out_result"]["cases"] > 0
    assert (nobody["conforming"], nobody["case_fitness"]["decided"]) == (0, 1)
    assert nobody["alignment_fitness"]["cases"] == 0

    _compare_recorded(
        answers,
        {
            str(noisy): "00000000-0000-4000-8000-000000000017",
            str(alone): "00000000-0000-4000-8000-000000000018",
            one["id"]: "00000000-0000-4000-8000-000000000019",
            both["id"]: "00000000-0000-4000-8000-000000000020",
            nobody["id"]: "00000000-0000-4000-8000-000000000022",
        },
    )


def test_the_recorded_answers_of_refusals_jobs_and_versions_are_what_the_api_gives(
    env: Env,
    import_dataset: Import,  # noqa: F811
    tiny: uuid.UUID,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A check refused for its size, the two writes refused in demo mode, a running job, a job
    whose model is gone, and a result of an earlier version beside the current one."""
    named = reference(env, "itsm.json")
    over_limit = env.settings.model_copy(update={"conformance_max_events": 1})
    with environment(over_limit, env.engine) as other:
        over = request(other, tiny, named)
    demo_settings = env.settings.model_copy(update={"mode": Mode.DEMO, "docs_enabled": False})
    with environment(demo_settings, env.engine) as demo:
        demo_check = request(demo, tiny, named)
        itsm = (REFERENCE_MODELS / "itsm.json").read_bytes()
        demo_import = demo.api.call("POST", MODELS, content=itsm)
    assert (over.status_code, demo_check.status_code, demo_import.status_code) == (422, 403, 403)

    # A job that a worker has claimed, and one whose model is gone when the worker reads it.
    clean = imported_log(import_dataset, "o2c-small")
    running = requested(env, clean, named)
    with env.engine.begin() as connection:
        assert conformance_jobs.claim(connection, uuid.UUID(running), "worker", 300) is not None
    gone = import_model(env, document({"activity": "A"}, "Gone"))
    orphaned = requested(env, clean, gone)
    with env.engine.begin() as connection:
        connection.execute(text("DELETE FROM reference_model WHERE id = :id"), {"id": gone})
    assert run(env, orphaned) is Outcome.FAILED

    # The earlier result is computed under another version; both are answered by this code.
    rewritten = FIXTURES / "same-instant-rewritten"
    versioned = import_dataset(rewritten / "events.csv", "versions", MAPPING)
    ruled = import_model(env, (rewritten / "model.json").read_bytes())
    with monkeypatch.context() as earlier:
        for module in (identity, pipeline, service):
            earlier.setattr(module, "ALGORITHM_VERSION", "0.9.0")
        old = checked(env, versioned, ruled)
    new = checked(env, versioned, ruled)

    answers: dict[str, Any] = {
        "refused-dataset-too-large": over.json(),
        "refused-demo-check": demo_check.json(),
        "refused-demo-import": demo_import.json(),
        "job-running": get_job(env, running),
        "job-failed-model-not-found": get_job(env, orphaned),
        "result-not-current": get_result(env, old["id"]),
        "results-of-dataset-not-current": env.api.call(
            "GET", CHECKS, CHECKS.format(dataset_id=versioned)
        ).json(),
    }
    # The path of a refused check holds the dataset's ID.
    for name in ("refused-dataset-too-large", "refused-demo-check"):
        path = answers[name]["instance"]
        answers[name]["instance"] = path.replace(str(tiny), "00000000-0000-4000-8000-000000000023")
    assert answers["refused-dataset-too-large"]["type"] == f"{PROBLEM}dataset-too-large"
    for name in ("refused-demo-check", "refused-demo-import"):
        assert answers[name]["type"] == f"{PROBLEM}demo-read-only"
    assert answers["job-running"]["status"] == "running"
    assert answers["job-failed-model-not-found"]["error"]["code"] == "model_not_found"
    assert answers["result-not-current"]["current"] is False
    listed = answers["results-of-dataset-not-current"]["items"]
    assert [(item["id"], item["current"]) for item in listed] == [
        (new["id"], True),
        (old["id"], False),
    ]

    _compare_recorded(
        answers,
        {
            str(tiny): "00000000-0000-4000-8000-000000000023",
            str(versioned): "00000000-0000-4000-8000-000000000024",
            running: "00000000-0000-4000-8000-000000000025",
            orphaned: "00000000-0000-4000-8000-000000000026",
            old["id"]: "00000000-0000-4000-8000-000000000027",
            new["id"]: "00000000-0000-4000-8000-000000000028",
            str(clean): "00000000-0000-4000-8000-000000000029",
        },
    )
