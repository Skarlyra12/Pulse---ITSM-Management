"""Organisational analyses against real PostgreSQL: request, job, publication, stored result,
totals, lists and contract (ADR-0047, ADR-0050).

Expected values come from the hand fixtures in ``datasets/synthetic/organization-fixtures`` and
from the counts that the design record states for the committed logs, never from the program's own
output. The counts of a resource are recorded steps and cases: they are no measure of
productivity, utilisation or individual performance, and a return is by itself neither rework nor
inefficiency.

The helpers of the API, of the worker and of the recorded answers serve ``test_sla`` and
``test_sla_rules`` too.
"""

import json
import logging
import time
import uuid
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import Engine, insert, select, text, update
from sqlalchemy.exc import IntegrityError
from test_conformance import _can_lock
from test_conformance_models import PROBLEM, REPOSITORY
from test_discovery import (  # noqa: F401  # fixtures and helpers shared with discovery
    SYNTHETIC,
    RecordingQueue,
    import_dataset,
)
from test_ingestion_api import MAPPING, ContractClient

from pulse.config import ResourceNames, Settings
from pulse.leasing import Outcome
from pulse.main import create_app
from pulse.modules.organization import identity, pipeline, service
from pulse.modules.organization import jobs as organization_jobs
from pulse.modules.organization.api import get_organization_queue
from pulse.modules.organization.engine import NETWORK_CONFIG, Network, analyse
from pulse.modules.organization.models import (
    OrganizationCase,
    OrganizationHandover,
    OrganizationJob,
    OrganizationPair,
    OrganizationResult,
)
from pulse.modules.organization.pipeline import FAILURE_TEXTS, OrganizationPipeline
from pulse.modules.organization.schemas import MAX_PAGE_BYTES, ResourceList, ResourceRef, fitting
from pulse.modules.organization.schemas import OrganizationCase as CaseView
from pulse.observability import configure_logging
from pulse.pagination import encode_cursor

pytestmark = pytest.mark.integration

FIXTURES = SYNTHETIC / "organization-fixtures"
RECORDED = REPOSITORY / "apps" / "web" / "src" / "test" / "organization"
WRITTEN_HERE = REPOSITORY / "dist" / "organization-responses"

ANALYSES = "/api/v1/datasets/{dataset_id}/organization"
JOB = "/api/v1/organization-jobs/{job_id}"
RESULT = "/api/v1/organization-results/{result_id}"
RESOURCES = RESULT + "/resources"
PAIRS = RESULT + "/pairs"
CASES = RESULT + "/cases"
HANDOVERS = RESULT + "/handovers"
EVENTS = "/api/v1/datasets/{dataset_id}/events"

TABLES = (
    "organization_result",
    "organization_resource",
    "organization_pair",
    "organization_case",
    "organization_handover",
)
CASE_COLUMNS = (
    "case_id",
    "steps",
    "attributed_steps",
    "other_events",
    "resources",
    "handovers",
    "same_resource",
    "resource_not_recorded",
    "order_not_recorded",
    "returns",
    "returned_to",
    "may_return_to",
)

Import = Callable[..., uuid.UUID]


# --- the API and the worker ------------------------------------------------------------------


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
    app.dependency_overrides[get_organization_queue] = lambda: queue
    with TestClient(app) as client:
        yield Env(ContractClient(client), queue, settings, engine)


@pytest.fixture
def env(ingestion_settings: Settings, sync_engine: Engine) -> Iterator[Env]:
    with environment(ingestion_settings, sync_engine) as found:
        yield found


def run(env: Env, job_id: str | uuid.UUID, settings: Settings | None = None) -> Outcome:
    worker = OrganizationPipeline(env.engine, settings or env.settings)
    return worker.run(uuid.UUID(str(job_id)))


def get(env: Env, template: str, params: dict[str, Any] | None = None, **path: Any) -> Any:
    response = env.api.call("GET", template, template.format(**path), params=params)
    assert response.status_code == 200, response.text
    return response.json()


def pages(env: Env, template: str, params: dict[str, Any] | None = None, **path: Any) -> list[Any]:
    """Every row of a list, followed from cursor to cursor."""
    query: dict[str, Any] = {"limit": 40, **(params or {})}
    found: list[Any] = []
    while True:
        page = get(env, template, query, **path)
        found += page["items"]
        if page["next_cursor"] is None:
            return found
        query["cursor"] = page["next_cursor"]


def rows(engine: Engine, statement: str, **values: Any) -> list[dict[str, Any]]:
    with engine.connect() as connection:
        return [dict(row._mapping) for row in connection.execute(text(statement), values)]


def scalar(engine: Engine, statement: str, **values: Any) -> Any:
    with engine.connect() as connection:
        return connection.execute(text(statement), values).scalar_one()


def request(env: Env, dataset: uuid.UUID, **kwargs: Any) -> Any:
    return env.api.call("POST", ANALYSES, ANALYSES.format(dataset_id=dataset), **kwargs)


def requested(env: Env, dataset: uuid.UUID) -> str:
    """The ID of a new pending job of an analysis."""
    response = request(env, dataset)
    assert response.status_code == 202, response.text
    job_id: str = response.json()["id"]
    return job_id


def analysed(env: Env, dataset: uuid.UUID) -> dict[str, Any]:
    """An analysis from request to stored result, as the API gives it."""
    job_id = requested(env, dataset)
    assert run(env, job_id) is Outcome.COMPLETED, get(env, JOB, job_id=job_id)
    result: dict[str, Any] = get(env, RESULT, result_id=get(env, JOB, job_id=job_id)["outcome_id"])
    return result


def imported(import_dataset: Import, folder: str, suffix: str = "csv") -> uuid.UUID:  # noqa: F811
    """A committed synthetic log, imported with the mapping of its manifest."""
    directory = SYNTHETIC / folder
    mapping = json.loads((directory / "manifest.json").read_text())["mapping"]
    return import_dataset(
        directory / f"events.{suffix}",
        f"{folder}-{suffix}",
        mapping["xes" if suffix == "xes" else "csv_json"],
    )


def stored_count(engine: Engine, tables: tuple[str, ...] = TABLES) -> int:
    total = 0
    for table in tables:
        total += scalar(engine, f"SELECT count(*) FROM {table}")  # noqa: S608
    return total


@pytest.fixture
def tiny(import_dataset: Import) -> uuid.UUID:  # noqa: F811
    return import_dataset(SYNTHETIC / "itsm-tiny" / "events.csv", "tiny", MAPPING)


# --- the hand fixtures, stored and answered (AC-1) ------------------------------------------------


def without_reasons(value: Any) -> Any:
    """An expectation without the ``why`` that its author wrote beside each value."""
    if isinstance(value, dict):
        return {name: without_reasons(item) for name, item in value.items() if name != "why"}
    if isinstance(value, list):
        return [without_reasons(item) for item in value]
    return value


def expected_of(name: str) -> dict[str, Any]:
    written = (FIXTURES / name / "expected.json").read_text(encoding="utf-8")
    expected: dict[str, Any] = without_reasons(json.loads(written))
    return expected


def log_fixtures() -> list[str]:
    return sorted(folder.name for folder in FIXTURES.iterdir() if folder.is_dir())


def of_fixture(import_dataset: Import, name: str) -> uuid.UUID:  # noqa: F811
    events = FIXTURES / name / expected_of(name)["events_file"]
    return import_dataset(events, name, MAPPING)


def answered_totals(totals: dict[str, Any]) -> dict[str, Any]:
    """What the API answers for a result with these hand-written count columns."""
    classes = (
        ("handovers", "cases_with_handover"),
        ("same_resource", "cases_with_same_resource"),
        ("resource_not_recorded", "cases_with_resource_not_recorded"),
        ("order_not_recorded", "cases_with_order_not_recorded"),
    )
    plain = (
        "events",
        "steps",
        "attributed_steps",
        "cases",
        "cases_without_steps",
        "cases_with_other_events",
        "cases_without_resource",
        "cases_with_unattributed_step",
        "resources",
        "pairs",
        "handover_pairs",
        "cases_returning",
    )
    return {
        **{name: totals[name] for name in plain},
        "cases_with_steps": totals["cases"] - totals["cases_without_steps"],
        "handovers": totals["handovers"],
        "order_not_recorded": totals["order_not_recorded"],
        "other_events": [
            {"lifecycle": lifecycle, "events": events}
            for lifecycle, events in sorted(totals["other_events"].items())
        ],
        "neighbouring": {
            "pairs": sum(totals[name] for name, _ in classes),
            **{name: {"pairs": totals[name], "cases": totals[cases]} for name, cases in classes},
            "at_least": totals["handovers"],
            "at_most": totals["handovers"] + totals["order_not_recorded"],
        },
        "returns": {
            "returning": totals["cases_returning"],
            "order_not_recorded": totals["cases_return_order_not_recorded"],
            "none": totals["cases_not_returning"],
            "no_resource": totals["cases_without_resource"],
        },
    }


@pytest.mark.parametrize("name", log_fixtures())
def test_a_fixture_is_stored_and_answered_as_it_was_written_by_hand(
    name: str,
    env: Env,
    import_dataset: Import,  # noqa: F811
) -> None:
    expected = expected_of(name)
    result = analysed(env, of_fixture(import_dataset, name))
    of = {"id": result["id"]}

    totals = rows(env.engine, "SELECT * FROM organization_result WHERE id = :id", **of)[0]
    assert {key: totals[key] for key in expected["totals"]} == expected["totals"]
    stored_resources = rows(
        env.engine,
        "SELECT number, name, steps, cases, handovers_out, handovers_in, partners, "
        "cases_returned_to, cases_may_return_to FROM organization_resource "
        "WHERE result_id = :id ORDER BY number",
        **of,
    )
    assert stored_resources == sorted(expected["resources"], key=lambda row: row["number"])
    stored_pairs = rows(
        env.engine,
        "SELECT a, b, handovers_ab, handovers_ba, handovers, cases FROM organization_pair "
        "WHERE result_id = :id ORDER BY a, b",
        **of,
    )
    assert stored_pairs == sorted(expected["pairs"], key=lambda row: (row["a"], row["b"]))
    cases = sorted(expected["cases"], key=lambda row: row["case_id"])
    stored_cases = rows(
        env.engine,
        f"SELECT {', '.join(CASE_COLUMNS)} FROM organization_case "  # noqa: S608
        "WHERE result_id = :id ORDER BY case_id",
        **of,
    )
    assert stored_cases == [{column: case[column] for column in CASE_COLUMNS} for case in cases]
    handovers = sorted(expected["handovers"], key=lambda row: (row["case_id"], row["place"]))
    stored_handovers = rows(
        env.engine,
        "SELECT case_id, place, from_number, to_number, from_record, to_record "
        "FROM organization_handover WHERE result_id = :id ORDER BY case_id, place",
        **of,
    )
    assert stored_handovers == handovers

    # The same values through the API.
    wanted = answered_totals(expected["totals"])
    assert {key: result[key] for key in wanted} == wanted
    bounds = result["neighbouring"]
    assert {"at_least": bounds["at_least"], "at_most": bounds["at_most"]} == expected["bounds"]
    names = {row["number"]: row["name"] for row in expected["resources"]}

    def ref(number: int) -> dict[str, Any]:
        return {"number": number, "label": names[number]}

    assert pages(env, RESOURCES, result_id=result["id"]) == [
        {
            "resource": ref(row["number"]),
            **{k: v for k, v in row.items() if k not in ("number", "name")},
        }
        for row in sorted(expected["resources"], key=lambda row: (-row["steps"], row["number"]))
    ]
    assert pages(env, PAIRS, result_id=result["id"]) == [
        {
            "a": ref(row["a"]),
            "b": ref(row["b"]),
            "handovers_ab": row["handovers_ab"],
            "handovers_ba": row["handovers_ba"],
            "cases": row["cases"],
        }
        for row in sorted(
            expected["pairs"],
            key=lambda row: (-row["handovers"], -row["cases"], row["a"], row["b"]),
        )
    ]

    def listed(numbers: list[int]) -> list[dict[str, Any]]:
        return [ref(number) for number in numbers[:10]]

    assert pages(env, CASES, result_id=result["id"]) == [
        {
            **{k: case[k] for k in CASE_COLUMNS if k not in ("resources", "returned_to")},
            "resources": len(case["resources"]),
            "first_resources": listed(case["resources"]),
            "returned_to": {
                "count": len(case["returned_to"]),
                "first_resources": listed(case["returned_to"]),
            },
            "may_return_to": {
                "count": len(case["may_return_to"]),
                "first_resources": listed(case["may_return_to"]),
            },
        }
        for case in cases
    ]
    given: list[Any] = []
    for case in cases:
        given += pages(env, HANDOVERS, {"case_id": case["case_id"]}, result_id=result["id"])
    assert given == [
        {
            "case_id": row["case_id"],
            "place": row["place"],
            "from": ref(row["from_number"]),
            "to": ref(row["to_number"]),
            "from_record": row["from_record"],
            "to_record": row["to_record"],
        }
        for row in handovers
    ]
    recount(env.engine, result["id"])


# --- every total is a count or a sum over stored rows (AC-7) ----------------------------------

_CASES = "SELECT count(*) FROM organization_case WHERE result_id = :id"
_STEP = "(lifecycle IS NULL OR lifecycle = 'complete')"
_EVENTS = "FROM event WHERE dataset_id = :dataset"
_HANDOVERS = "FROM organization_handover WHERE result_id = :id"


def _sum(column: str) -> str:
    return f"SELECT coalesce(sum({column}), 0) FROM organization_case WHERE result_id = :id"  # noqa: S608


# One statement per count column of a result. ``other_events`` is grouped, below.
COUNTS = {
    "events": f"SELECT count(*) {_EVENTS}",
    "steps": f"SELECT count(*) {_EVENTS} AND {_STEP}",
    "attributed_steps": f"SELECT count(*) {_EVENTS} AND {_STEP} AND resource IS NOT NULL",
    "cases": _CASES,
    "cases_without_steps": f"{_CASES} AND steps = 0",
    "cases_with_other_events": f"{_CASES} AND other_events > 0",
    "cases_without_resource": f"{_CASES} AND steps > 0 AND cardinality(resources) = 0",
    "cases_with_unattributed_step": f"{_CASES} AND attributed_steps < steps",
    "resources": "SELECT count(*) FROM organization_resource WHERE result_id = :id",
    "pairs": "SELECT count(*) FROM organization_pair WHERE result_id = :id",
    "handover_pairs": f"SELECT count(DISTINCT (from_number, to_number)) {_HANDOVERS}",
    "handovers": f"SELECT count(*) {_HANDOVERS}",
    "same_resource": _sum("same_resource"),
    "resource_not_recorded": _sum("resource_not_recorded"),
    "order_not_recorded": _sum("order_not_recorded"),
    "cases_with_handover": f"{_CASES} AND handovers > 0",
    "cases_with_same_resource": f"{_CASES} AND same_resource > 0",
    "cases_with_resource_not_recorded": f"{_CASES} AND resource_not_recorded > 0",
    "cases_with_order_not_recorded": f"{_CASES} AND order_not_recorded > 0",
    "cases_returning": f"{_CASES} AND returns = 'returns'",
    "cases_return_order_not_recorded": f"{_CASES} AND returns = 'order_not_recorded'",
    "cases_not_returning": f"{_CASES} AND returns = 'none'",
}
_STEPS_OF = (
    "FROM event e WHERE e.dataset_id = :dataset AND e.resource = r.name "
    "AND (e.lifecycle IS NULL OR e.lifecycle = 'complete')"
)
_CASES_WHERE = "(SELECT count(*) FROM organization_case c WHERE c.result_id = :id AND "
# Every row of a resource, a pair or a case that does not agree with the rows beside it.
DISAGREEING = {
    "resource": (
        "SELECT r.number FROM organization_resource r WHERE r.result_id = :id AND ("  # noqa: S608
        f"r.steps <> (SELECT count(*) {_STEPS_OF}) "
        f"OR r.cases <> (SELECT count(DISTINCT e.case_id) {_STEPS_OF}) "
        f"OR r.handovers_out <> (SELECT count(*) {_HANDOVERS} AND from_number = r.number) "
        f"OR r.handovers_in <> (SELECT count(*) {_HANDOVERS} AND to_number = r.number) "
        "OR r.partners <> (SELECT count(*) FROM organization_pair p "
        "WHERE p.result_id = :id AND r.number IN (p.a, p.b)) "
        f"OR r.cases_returned_to <> {_CASES_WHERE} r.number = ANY(c.returned_to)) "
        f"OR r.cases_may_return_to <> {_CASES_WHERE} r.number = ANY(c.may_return_to)))"
    ),
    "pair": (
        "SELECT p.a, p.b FROM organization_pair p WHERE p.result_id = :id AND ("  # noqa: S608
        f"p.handovers_ab <> (SELECT count(*) {_HANDOVERS} "
        "AND from_number = p.a AND to_number = p.b) "
        f"OR p.handovers_ba <> (SELECT count(*) {_HANDOVERS} "
        "AND from_number = p.b AND to_number = p.a) "
        "OR p.handovers <> p.handovers_ab + p.handovers_ba "
        f"OR p.cases <> {_CASES_WHERE} c.resources @> ARRAY[p.a, p.b]))"
    ),
    "case": (
        "SELECT c.case_id FROM organization_case c WHERE c.result_id = :id "  # noqa: S608
        f"AND c.handovers <> (SELECT count(*) {_HANDOVERS} AND case_id = c.case_id)"
    ),
}


def recount(engine: Engine, result_id: str) -> None:
    """Every total of a stored analysis, counted again from stored rows and the dataset's events."""
    result = rows(engine, "SELECT * FROM organization_result WHERE id = :id", id=result_id)[0]
    of = {"id": result_id, "dataset": result["dataset_id"]}
    for column, statement in COUNTS.items():
        assert result[column] == scalar(engine, statement, **of), column
    others = rows(
        engine,
        f"SELECT lifecycle, count(*) AS events {_EVENTS} AND NOT {_STEP} GROUP BY lifecycle",
        dataset=result["dataset_id"],
    )
    assert result["other_events"] == {row["lifecycle"]: row["events"] for row in others}
    for table, statement in DISAGREEING.items():
        assert rows(engine, statement, **of) == [], table


def lists_agree(env: Env, result: dict[str, Any]) -> None:
    """Every figure of an analysis opens onto a list of its length, or onto cases whose own counts
    add up to it. The steps of one resource are the exception that the data model names."""
    of = result["id"]

    def cases(**narrowing: Any) -> list[Any]:
        return pages(env, CASES, narrowing, result_id=of)

    every = cases()
    assert len(every) == result["cases"]
    assert sum(row["steps"] for row in every) == result["steps"]
    assert sum(row["attributed_steps"] for row in every) == result["attributed_steps"]
    assert len(cases(returns="without_steps")) == result["cases_without_steps"]
    for value, member in (
        ("returns", "returning"),
        ("order_not_recorded", "order_not_recorded"),
        ("none", "none"),
        ("no_resource", "no_resource"),
    ):
        assert len(cases(returns=value)) == result["returns"][member], value
    for pair_class, member in (
        ("handover", "handovers"),
        ("same_resource", "same_resource"),
        ("resource_not_recorded", "resource_not_recorded"),
        ("order_not_recorded", "order_not_recorded"),
    ):
        listed = cases(pair_class=pair_class)
        figure = result["neighbouring"][member]
        assert len(listed) == figure["cases"], pair_class
        assert sum(row[member] for row in listed) == figure["pairs"], pair_class
    unattributed = cases(unattributed_step=True)
    assert len(unattributed) == result["cases_with_unattributed_step"]
    assert sum(row["steps"] - row["attributed_steps"] for row in unattributed) == (
        result["steps"] - result["attributed_steps"]
    )
    others = cases(other_events=True)
    assert len(others) == result["cases_with_other_events"]
    assert sum(row["other_events"] for row in others) == sum(
        row["events"] for row in result["other_events"]
    )

    resources = pages(env, RESOURCES, result_id=of)
    assert len(resources) == result["resources"]
    assert sum(row["steps"] for row in resources) == result["attributed_steps"]
    pairs = pages(env, PAIRS, result_id=of)
    assert len(pairs) == result["pairs"]
    handovers = result["neighbouring"]["handovers"]["pairs"]
    assert sum(row["handovers_ab"] + row["handovers_ba"] for row in pairs) == handovers
    with_handover = pages(env, PAIRS, {"handovers": True}, result_id=of)
    assert with_handover == [row for row in pairs if row["handovers_ab"] + row["handovers_ba"]]

    for row in resources:
        number = row["resource"]["number"]
        assert len(cases(resource=number)) == row["cases"]
        assert len(cases(returned_to=number)) == row["cases_returned_to"]
        assert len(cases(may_return_to=number)) == row["cases_may_return_to"]
        given = pages(env, HANDOVERS, {"from": number}, result_id=of)
        assert len(given) == row["handovers_out"]
        received = pages(env, HANDOVERS, {"to": number}, result_id=of)
        assert len(received) == row["handovers_in"]
        assert len(pages(env, PAIRS, {"resource": number}, result_id=of)) == row["partners"]
        assert pages(env, RESOURCES, {"number": number}, result_id=of) == [row]
    for row in pairs:
        a, b = row["a"]["number"], row["b"]["number"]
        assert (
            len(pages(env, HANDOVERS, {"from": a, "to": b}, result_id=of)) == (row["handovers_ab"])
        )
        assert (
            len(pages(env, HANDOVERS, {"from": b, "to": a}, result_id=of)) == (row["handovers_ba"])
        )
        assert len(cases(resource=a, **{"with": b})) == row["cases"]


@pytest.mark.parametrize("name", ["returns", "one-instant", "missing-resource", "lifecycle"])
def test_each_figure_of_a_fixture_opens_onto_its_rows(
    name: str,
    env: Env,
    import_dataset: Import,  # noqa: F811
) -> None:
    lists_agree(env, analysed(env, of_fixture(import_dataset, name)))


@pytest.mark.parametrize(
    ("folder", "counts"),
    [
        # The counts of the design record (interface, section 3): events, completed activities,
        # those that name a resource, and the four classes of neighbouring pairs.
        ("itsm-small", (571, 571, 396, 110, 171, 190, 0)),
        ("o2c-small", (736, 636, 506, None, None, None, None)),
    ],
)
def test_the_committed_logs_add_up_and_have_the_counts_of_the_record(
    folder: str,
    counts: tuple[int | None, ...],
    env: Env,
    import_dataset: Import,  # noqa: F811
) -> None:
    result = analysed(env, imported(import_dataset, folder))
    events, steps, attributed, *classes = counts

    assert (result["events"], result["steps"], result["attributed_steps"]) == (
        events,
        steps,
        attributed,
    )
    if folder == "itsm-small":
        assert [
            result["neighbouring"][name]["pairs"]
            for name in (
                "handovers",
                "same_resource",
                "resource_not_recorded",
                "order_not_recorded",
            )
        ] == classes
    else:
        assert result["other_events"] == [{"lifecycle": "start", "events": 100}]
    recount(env.engine, result["id"])
    lists_agree(env, result)


def test_a_list_read_one_row_at_a_time_is_the_whole_list(
    env: Env,
    import_dataset: Import,  # noqa: F811
) -> None:
    result = analysed(env, of_fixture(import_dataset, "returns"))
    of = result["id"]

    for template, narrowing in (
        (RESOURCES, {}),
        (PAIRS, {}),
        (CASES, {}),
        (CASES, {"returns": "returns"}),
        (HANDOVERS, {"from": 1}),
        (HANDOVERS, {"to": 1}),
        (HANDOVERS, {"from": 1, "to": 2}),
        (HANDOVERS, {"case_id": "C3"}),
    ):
        whole = pages(env, template, {"limit": 100, **narrowing}, result_id=of)
        single = pages(env, template, {"limit": 1, **narrowing}, result_id=of)
        assert len(whole) > 1, (template, narrowing)
        assert single == whole, (template, narrowing)


# --- one result for the same inputs (AC-6) ----------------------------------------------------


def test_one_log_in_three_formats_gives_one_checksum(
    env: Env,
    import_dataset: Import,  # noqa: F811
) -> None:
    results = [
        analysed(env, imported(import_dataset, "o2c-small", suffix))
        for suffix in ("csv", "json", "xes")
    ]

    assert len({result["id"] for result in results}) == 3  # three datasets
    assert len({result["checksum"] for result in results}) == 1


def test_a_recomputed_result_is_the_stored_one_and_a_different_one_fails_the_job(
    env: Env, tiny: uuid.UUID, monkeypatch: pytest.MonkeyPatch
) -> None:
    first = analysed(env, tiny)
    stored = stored_count(env.engine)

    def forget() -> None:
        with env.engine.begin() as connection:
            connection.execute(text("DELETE FROM organization_job"))

    forget()
    again = analysed(env, tiny)
    assert again == first
    assert stored_count(env.engine) == stored

    forget()
    monkeypatch.setattr(Network, "checksum", lambda self: "f" * 64)
    job_id = requested(env, tiny)
    assert run(env, job_id) is Outcome.FAILED

    assert get(env, JOB, job_id=job_id)["error"] == {
        "code": "checksum_mismatch",
        "detail": FAILURE_TEXTS["checksum_mismatch"],
    }
    assert get(env, RESULT, result_id=first["id"]) == first
    assert stored_count(env.engine) == stored


# --- requests and jobs (AC-9) -----------------------------------------------------------------


def test_a_request_is_a_job_that_identical_requests_share(env: Env, tiny: uuid.UUID) -> None:
    first = request(env, tiny)
    second = request(env, tiny)

    assert (first.status_code, second.status_code) == (202, 202), first.text
    job_id = first.json()["id"]
    assert second.json()["id"] == job_id
    assert first.headers["location"] == JOB.format(job_id=job_id)
    assert env.queue.sent == [uuid.UUID(job_id)]
    assert first.json()["kind"] == "organization"
    assert first.json()["rule_id"] is None
    assert first.json()["outcome_id"] is None

    assert run(env, job_id) is Outcome.COMPLETED
    done = get(env, JOB, job_id=job_id)
    third = request(env, tiny)

    assert third.status_code == 200, third.text
    assert third.json() == done
    assert done["config"] == NETWORK_CONFIG
    assert {name for name, value in done["timings"].items() if value is not None} == {
        "retrieval_ms",
        "analysis_ms",
        "verification_ms",
        "serialization_ms",
        "persistence_ms",
        "end_to_end_ms",
    }
    assert env.queue.sent == [uuid.UUID(job_id)]
    listed = pages(env, ANALYSES, dataset_id=tiny)
    assert [item["id"] for item in listed] == [done["outcome_id"]]
    assert listed[0]["current"] is True


def test_a_result_of_an_older_version_stays_beside_the_new_one(
    env: Env, tiny: uuid.UUID, monkeypatch: pytest.MonkeyPatch
) -> None:
    old = analysed(env, tiny)

    for module in (identity, pipeline, service):
        monkeypatch.setattr(module, "NETWORK_ALGORITHM_VERSION", "9.9.9")
    new = analysed(env, tiny)

    assert new["id"] != old["id"]
    assert (new["current"], new["algorithm_version"]) == (True, "9.9.9")
    kept = get(env, RESULT, result_id=old["id"])
    assert kept == old | {"current": False}
    listed = pages(env, ANALYSES, {"limit": 1}, dataset_id=tiny)
    assert [(item["id"], item["current"]) for item in listed] == [
        (new["id"], True),
        (old["id"], False),
    ]


def test_results_and_jobs_leave_with_their_dataset(env: Env, tiny: uuid.UUID) -> None:
    result = analysed(env, tiny)

    assert env.api.client.delete(f"/api/v1/datasets/{tiny}").status_code == 204

    assert stored_count(env.engine) == 0
    assert scalar(env.engine, "SELECT count(*) FROM organization_job") == 0
    gone = env.api.call("GET", RESULT, RESULT.format(result_id=result["id"]))
    assert gone.status_code == 404
    assert gone.json()["type"] == f"{PROBLEM}organization-result-not-found"


def test_unknown_things_are_not_found(env: Env) -> None:
    unknown = uuid.uuid4()
    for template, path, code in (
        (ANALYSES, ANALYSES.format(dataset_id=unknown), "dataset-not-found"),
        (JOB, JOB.format(job_id=unknown), "organization-job-not-found"),
        (RESULT, RESULT.format(result_id=unknown), "organization-result-not-found"),
        (RESOURCES, RESOURCES.format(result_id=unknown), "organization-result-not-found"),
        (PAIRS, PAIRS.format(result_id=unknown), "organization-result-not-found"),
        (CASES, CASES.format(result_id=unknown), "organization-result-not-found"),
    ):
        response = env.api.call("GET", template, path)
        assert response.status_code == 404, (template, response.text)
        assert response.json()["type"] == f"{PROBLEM}{code}"

    response = request(env, unknown)
    assert response.status_code == 404, response.text
    assert env.queue.sent == []


def test_parameters_that_cannot_be_read_are_refused(env: Env, tiny: uuid.UUID) -> None:
    of = analysed(env, tiny)["id"]
    refused: tuple[tuple[str, dict[str, Any], str], ...] = (
        (PAIRS, {"resource": 99}, "unknown-resource"),
        (CASES, {"resource": 99}, "unknown-resource"),
        (CASES, {"resource": 1, "with": 99}, "unknown-resource"),
        (CASES, {"returned_to": 99}, "unknown-resource"),
        (HANDOVERS, {"from": 99}, "unknown-resource"),
        (CASES, {"with": 1}, "invalid-organization-request"),
        (HANDOVERS, {}, "invalid-organization-request"),
        (HANDOVERS, {"case_id": "INC-1", "from": 1}, "invalid-organization-request"),
    )

    for template, params, code in refused:
        response = env.api.call("GET", template, template.format(result_id=of), params=params)
        assert response.status_code == 422, (params, response.text)
        assert response.json()["type"] == f"{PROBLEM}{code}", params
    # A number that the result does not have keeps no row of the list of resources.
    assert pages(env, RESOURCES, {"number": 99}, result_id=of) == []


def test_a_cursor_holds_only_for_its_list_and_parameters(env: Env, tiny: uuid.UUID) -> None:
    of = analysed(env, tiny)["id"]
    path = CASES.format(result_id=of)
    first = get(env, CASES, {"limit": 1}, result_id=of)["next_cursor"]

    for template, target, params, code in (
        (CASES, path, {"cursor": first, "other_events": False}, "cursor-mismatch"),
        (PAIRS, PAIRS.format(result_id=of), {"cursor": first}, "cursor-mismatch"),
        (CASES, path, {"cursor": "not-a-cursor"}, "invalid-cursor"),
        (CASES, path, {"cursor": encode_cursor([5], scope="x")}, "cursor-mismatch"),
    ):
        response = env.api.call("GET", template, target, params=params)
        assert response.status_code == 400, (code, response.text)
        assert response.json()["type"] == f"{PROBLEM}{code}"


def test_a_read_that_takes_too_long_is_stopped(
    ingestion_settings: Settings, sync_engine: Engine, tiny: uuid.UUID
) -> None:
    impatient = ingestion_settings.model_copy(update={"provenance_timeout_ms": 200})
    with environment(impatient, sync_engine) as env:
        of = analysed(env, tiny)["id"]
        reads: tuple[tuple[str, str, dict[str, Any]], ...] = (
            (ANALYSES, ANALYSES.format(dataset_id=tiny), {}),
            (RESULT, RESULT.format(result_id=of), {}),
            (RESOURCES, RESOURCES.format(result_id=of), {}),
            (PAIRS, PAIRS.format(result_id=of), {}),
            (CASES, CASES.format(result_id=of), {}),
            (HANDOVERS, HANDOVERS.format(result_id=of), {"case_id": "INC-1"}),
        )
        for template, path, params in reads:
            with sync_engine.connect() as other:
                other.execute(text("LOCK TABLE organization_result IN ACCESS EXCLUSIVE MODE"))

                response = env.api.call("GET", template, path, params=params)

                other.rollback()
            assert response.status_code == 503, (template, response.text)
            assert response.json()["type"] == f"{PROBLEM}provenance-timeout"


# --- limits (AC-8) ----------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("setting", "needed", "code"),
    [
        ("organization_max_events", 24, "too_many_events"),
        ("organization_max_resources", 5, "too_many_resources"),
        ("organization_max_pairs", 5, "too_many_resource_pairs"),
    ],
)
def test_a_limit_is_accepted_at_its_value_and_refused_one_above(
    env: Env, tiny: uuid.UUID, setting: str, needed: int, code: str
) -> None:
    job_id = requested(env, tiny)
    under = env.settings.model_copy(update={setting: needed - 1})

    assert run(env, job_id, under) is Outcome.FAILED

    assert get(env, JOB, job_id=job_id)["error"] == {
        "code": code,
        "detail": FAILURE_TEXTS[code].format(limit=needed - 1),
    }
    assert stored_count(env.engine) == 0

    at = env.settings.model_copy(update={setting: needed})
    assert run(env, requested(env, tiny), at) is Outcome.COMPLETED


def test_a_dataset_over_the_event_limit_is_refused_at_the_request(
    ingestion_settings: Settings, sync_engine: Engine, tiny: uuid.UUID
) -> None:
    limited = ingestion_settings.model_copy(update={"organization_max_events": 23})
    with environment(limited, sync_engine) as env:
        response = request(env, tiny)

        assert response.status_code == 422, response.text
        assert response.json()["type"] == f"{PROBLEM}dataset-too-large"
        assert "23" in response.json()["detail"]
        assert env.queue.sent == []


# --- the lease and publication (AC-9) ---------------------------------------------------------


def _claimed_by_another(env: Env, job_id: str) -> bool:
    with env.engine.begin() as connection:
        return organization_jobs.claim(connection, uuid.UUID(job_id), "worker-b", 300) is not None


def test_an_analysis_longer_than_its_lease_keeps_it(
    env: Env, tiny: uuid.UUID, monkeypatch: pytest.MonkeyPatch
) -> None:
    job_id = requested(env, tiny)
    short = env.settings.model_copy(update={"organization_lease_seconds": 1})
    real = analyse
    taken: list[bool] = []

    def slow(events: Any, limits: Any, progress: Callable[[], None]) -> Any:
        for _ in range(4):
            time.sleep(0.4)
            progress()
            taken.append(_claimed_by_another(env, job_id))
        return real(events, limits, progress)

    monkeypatch.setattr(pipeline, "analyse", slow)

    assert run(env, job_id, short) is Outcome.COMPLETED
    assert taken == [False] * 4


@pytest.mark.parametrize("at", ["inside the engine", "at a stage boundary"])
def test_an_attempt_that_loses_its_lease_stores_nothing(
    env: Env, tiny: uuid.UUID, monkeypatch: pytest.MonkeyPatch, at: str
) -> None:
    job_id = requested(env, tiny)
    went_on: list[bool] = []

    def steal() -> None:
        with env.engine.begin() as connection:
            connection.execute(update(OrganizationJob).values(lease_owner="worker-b"))

    if at == "inside the engine":
        short = env.settings.model_copy(update={"organization_lease_seconds": 1})

        def stolen(events: Any, limits: Any, progress: Callable[[], None]) -> Any:
            steal()
            time.sleep(0.5)
            progress()  # the renewal is refused, and the computation ends here
            went_on.append(True)

        monkeypatch.setattr(pipeline, "analyse", stolen)
        assert run(env, job_id, short) is Outcome.SKIPPED
    else:  # the heartbeat that follows the checksum notices it
        real = Network.checksum

        def checksum(self: Network) -> str:
            found = real(self)
            steal()
            return found

        monkeypatch.setattr(Network, "checksum", checksum)
        assert run(env, job_id) is Outcome.SKIPPED

    assert went_on == []
    assert stored_count(env.engine) == 0
    job = get(env, JOB, job_id=job_id)
    assert (job["status"], job["error"]) == ("running", None)


def test_publication_holds_the_job_and_the_dataset(
    env: Env, tiny: uuid.UUID, monkeypatch: pytest.MonkeyPatch
) -> None:
    job_id = requested(env, tiny)
    free: list[list[str]] = []
    real = pipeline._publish_analysis

    def looking(*arguments: Any) -> None:
        held: tuple[tuple[str, str | uuid.UUID], ...] = (
            ("organization_job", job_id),
            ("dataset", tiny),
        )
        free.append([table for table, row_id in held if _can_lock(env.engine, table, row_id)])
        real(*arguments)

    monkeypatch.setattr(pipeline, "_publish_analysis", looking)

    assert run(env, job_id) is Outcome.COMPLETED
    assert free == [[]]


def test_a_publication_that_fails_halfway_stores_nothing(
    env: Env, tiny: uuid.UUID, monkeypatch: pytest.MonkeyPatch
) -> None:
    job_id = requested(env, tiny)
    copied: list[str] = []
    real = pipeline._copy_frame

    def copy(connection: Any, table: str, frame: Any) -> None:
        if len(copied) == 2:
            raise RuntimeError("no third table")
        real(connection, table, frame)
        copied.append(table)

    monkeypatch.setattr(pipeline, "_copy_frame", copy)

    assert run(env, job_id) is Outcome.FAILED

    assert copied == ["organization_resource", "organization_pair"]
    assert stored_count(env.engine) == 0
    assert get(env, JOB, job_id=job_id)["error"]["code"] == "internal_error"


def test_a_dataset_deleted_under_an_attempt_takes_the_job_with_it(
    env: Env, tiny: uuid.UUID, monkeypatch: pytest.MonkeyPatch
) -> None:
    job_id = requested(env, tiny)
    real = Network.checksum

    def checksum(self: Network) -> str:
        found = real(self)
        with env.engine.begin() as connection:
            connection.execute(text("DELETE FROM dataset"))
        return found

    monkeypatch.setattr(Network, "checksum", checksum)

    assert run(env, job_id) is Outcome.SKIPPED

    assert stored_count(env.engine) == 0
    assert scalar(env.engine, "SELECT count(*) FROM organization_job") == 0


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
    target = logging.getLogger("pulse.organization")
    target.addHandler(recorder)
    yield recorder.seen
    target.removeHandler(recorder)


def test_a_broken_invariant_stores_nothing(
    env: Env, tiny: uuid.UUID, monkeypatch: pytest.MonkeyPatch, logged: list[str]
) -> None:
    job_id = requested(env, tiny)
    monkeypatch.setattr(
        pipeline, "network_violations", lambda *_, **__: ["a count differs: 1 and 2"]
    )

    assert run(env, job_id) is Outcome.FAILED

    assert get(env, JOB, job_id=job_id)["error"]["code"] == "invariant_violation"
    assert stored_count(env.engine) == 0
    assert any("a count differs: 1 and 2" in line for line in logged)


@pytest.mark.parametrize(
    ("code", "change"),
    [
        (
            "algorithm_version_mismatch",
            "UPDATE organization_job SET algorithm_version = '0.0.0'",
        ),
        (
            "dataset_changed",
            "UPDATE organization_job SET dataset_fingerprint = :fingerprint, cache_key = :key",
        ),
    ],
)
def test_a_job_that_asks_for_something_else_ends_with_the_text_of_its_code(
    env: Env, tiny: uuid.UUID, code: str, change: str
) -> None:
    job_id = requested(env, tiny)
    other = "a" * 64
    with env.engine.begin() as connection:
        connection.execute(
            text(change), {"fingerprint": other, "key": identity.analysis_cache_key(other)}
        )

    assert run(env, job_id) is Outcome.FAILED

    assert get(env, JOB, job_id=job_id)["error"] == {"code": code, "detail": FAILURE_TEXTS[code]}
    assert stored_count(env.engine) == 0


def test_a_failure_text_and_a_log_line_hold_nothing_of_the_log(
    env: Env, tiny: uuid.UUID, logged: list[str]
) -> None:
    job_id = requested(env, tiny)
    under = env.settings.model_copy(update={"organization_max_resources": 1})

    assert run(env, job_id, under) is Outcome.FAILED

    said = [json.dumps(get(env, JOB, job_id=job_id)["error"]), *logged]
    assert any("organization.too_many_resources" in line for line in logged)
    for value in ("Network Ops", "Service Desk L1", "INC-1", "Register incident"):
        assert not any(value in line for line in said), value


# --- what the database refuses (AC-10, AC-12) -------------------------------------------------


def test_a_result_and_its_tables_cannot_be_changed(env: Env, tiny: uuid.UUID) -> None:
    analysed(env, tiny)

    for table in TABLES:
        assert scalar(env.engine, f"SELECT count(*) FROM {table}") > 0, table  # noqa: S608
        key = "id" if table == "organization_result" else "result_id"
        with pytest.raises(IntegrityError, match="immutable"), env.engine.begin() as connection:
            connection.execute(text(f"UPDATE {table} SET {key} = {key}"))  # noqa: S608


def stored_row(engine: Engine, table: type[Any], *where: Any) -> dict[str, Any]:
    with engine.connect() as connection:
        found = connection.execute(select(table.__table__).where(*where).limit(1)).one()
    return dict(found._mapping)


def refused(engine: Engine, table: type[Any], row: dict[str, Any], constraint: str) -> None:
    with pytest.raises(IntegrityError, match=constraint), engine.begin() as connection:
        connection.execute(insert(table.__table__).values(**row))


def test_the_tables_refuse_rows_that_contradict_themselves(env: Env, tiny: uuid.UUID) -> None:
    analysed(env, tiny)
    engine = env.engine

    result = stored_row(engine, OrganizationResult)
    fresh = result | {"id": uuid.uuid4(), "cache_key": "a" * 64}
    with_steps = result["cases"] - result["cases_without_steps"]
    for constraint, changed in (
        ("neighbouring_classes", {"handovers": result["handovers"] + 1}),
        ("return_classes", {"cases_returning": result["cases_returning"] + 1}),
        ("attributed_steps", {"attributed_steps": result["steps"] + 1}),
        ("cases_of_classes", {"cases_with_handover": with_steps + 1}),
        ("classes_have_cases", {"cases_with_handover": 0}),
    ):
        refused(engine, OrganizationResult, fresh | changed, f"ck_organization_result_{constraint}")
    refused(
        engine,
        OrganizationResult,
        result | {"id": uuid.uuid4()},
        "uq_organization_result_cache_key",
    )

    pair = stored_row(engine, OrganizationPair)
    refused(
        engine,
        OrganizationPair,
        pair | {"a": pair["b"], "b": pair["a"]},
        "ck_organization_pair_smaller_first",
    )
    refused(
        engine,
        OrganizationPair,
        pair | {"a": 100, "b": 101, "cases": 0},
        "ck_organization_pair_common_case",
    )

    case = stored_row(engine, OrganizationCase, OrganizationCase.case_id == "INC-1") | {
        "case_id": "another"
    }
    for constraint, changed in (
        ("neighbouring_classes", {"handovers": case["handovers"] + 1}),
        ("returns", {"returns": "x", "returned_to": []}),
        ("returns_of_steps", {"returns": None, "returned_to": []}),
        ("returned_to", {"returns": "none", "returned_to": [1]}),
    ):
        # The name is followed by a quote: ``returns`` must not be met by ``returns_of_steps``.
        refused(engine, OrganizationCase, case | changed, f'ck_organization_case_{constraint}"')

    handover = stored_row(engine, OrganizationHandover)
    refused(
        engine,
        OrganizationHandover,
        handover | {"place": 100, "to_number": handover["from_number"]},
        "ck_organization_handover_two_resources",
    )

    job = stored_row(engine, OrganizationJob) | {"id": uuid.uuid4()}
    refused(engine, OrganizationJob, job, "uq_organization_job_live_cache_key")
    failed = job | {"status": "failed"}
    refused(
        engine,
        OrganizationJob,
        failed | {"rule_id": uuid.uuid4()},
        "ck_organization_job_rule_of_kind",
    )
    for column, constraint in (
        ("status", "ck_organization_job_organization_status"),
        ("kind", "ck_organization_job_organization_kind"),
    ):
        with pytest.raises(IntegrityError, match=constraint), engine.begin() as connection:
            connection.execute(text(f"UPDATE organization_job SET {column} = 'x'"))  # noqa: S608
    with engine.begin() as connection:  # a failed job leaves its key free
        connection.execute(insert(OrganizationJob).values(**failed))


# --- labels and bytes (AC-13, AC-14) ----------------------------------------------------------


def test_a_resource_has_one_label_in_every_list_of_a_pseudonymised_deployment(
    env: Env, tiny: uuid.UUID, ingestion_settings: Settings
) -> None:
    of = analysed(env, tiny)["id"]
    recorded = get(env, EVENTS, {"limit": 500}, dataset_id=tiny)["items"]
    coded = ingestion_settings.model_copy(
        update={
            "resource_names": ResourceNames.PSEUDONYMISED,
            # Put together here: no key stands in the file.
            "resource_pseudonym_key": SecretStr("-".join(["made", "up"] * 5)),
        }
    )
    with environment(coded, env.engine) as other:
        listed = get(other, EVENTS, {"limit": 500}, dataset_id=tiny)["items"]
        resources = pages(other, RESOURCES, result_id=of)
        pairs = pages(other, PAIRS, result_id=of)
        cases = pages(other, CASES, result_id=of)
        handovers = pages(other, HANDOVERS, {"case_id": "INC-2"}, result_id=of)

    label_of_event = {event["event_id"]: event["resource"] for event in listed}
    label_of_name = {
        event["resource"]: label_of_event[event["event_id"]]
        for event in recorded
        if event["resource"] is not None
    }
    names = {
        row["number"]: row["name"]
        for row in rows(
            env.engine,
            "SELECT number, name FROM organization_resource WHERE result_id = :id",
            id=of,
        )
    }
    refs = [row["resource"] for row in resources]
    refs += [ref for row in pairs for ref in (row["a"], row["b"])]
    refs += [ref for row in cases for ref in row["first_resources"]]
    refs += [ref for row in handovers for ref in (row["from"], row["to"])]

    assert handovers
    for ref in refs:
        assert ref["label"] == label_of_name[names[ref["number"]]]
        assert ref["label"] != names[ref["number"]]


def _long_names_log(tmp_path: Path, cases: int) -> Path:
    """Cases of eleven resources with names of the greatest length, each returning to all."""
    names = [f"{number:02d}" + "é" * 4094 for number in range(11)]
    lines = ["case_id,activity,timestamp,resource,lifecycle"]
    for case in range(cases):
        lines += [
            f"C{case},Work,2026-01-01T00:{step:02d}:00Z,{name},complete"
            for step, name in enumerate(names + names)
        ]
    path = tmp_path / "events.csv"
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def test_a_page_ends_before_the_row_that_would_pass_its_bytes(
    env: Env,
    import_dataset: Import,  # noqa: F811
    tmp_path: Path,
) -> None:
    mapping = {name: value for name, value in MAPPING.items() if name != "attributes"}
    of = analysed(env, import_dataset(_long_names_log(tmp_path, 8), "long", mapping))["id"]
    path = CASES.format(result_id=of)

    response = env.api.call("GET", CASES, path, params={"limit": 500})
    page = response.json()
    every = pages(env, CASES, {"limit": 500}, result_id=of)

    assert [row["case_id"] for row in every] == [f"C{case}" for case in range(8)]
    assert page["next_cursor"] is not None
    assert 0 < len(page["items"]) < 8
    assert len(response.content) <= MAX_PAGE_BYTES
    following = CaseView.model_validate(every[len(page["items"])]).model_dump_json()
    assert len(response.content) + len(following.encode()) > MAX_PAGE_BYTES
    assert len(every[0]["returned_to"]["first_resources"]) == 10
    assert every[0]["returned_to"]["count"] == 11


def test_the_largest_row_fits_a_page_and_the_limit_is_a_mebibyte() -> None:
    """One case ID and thirty labels, each of 4,096 characters that take six bytes each."""
    longest = "\x01" * 4096
    refs = [ResourceRef(number=number, label=longest) for number in range(1, 11)]
    largest = CaseView(
        case_id=longest,
        steps=2**31 - 1,
        attributed_steps=2**31 - 1,
        other_events=2**31 - 1,
        resources=50_000,
        first_resources=refs,
        handovers=2**31 - 1,
        same_resource=2**31 - 1,
        resource_not_recorded=2**31 - 1,
        order_not_recorded=2**31 - 1,
        returns="order_not_recorded",
        returned_to=ResourceList(count=50_000, first_resources=refs),
        may_return_to=ResourceList(count=50_000, first_resources=refs),
    )

    def cursor_of(count: int) -> str:
        return encode_cursor([longest], scope="x")

    assert MAX_PAGE_BYTES == 1_048_576
    assert len(largest.model_dump_json().encode()) + len(cursor_of(1)) < MAX_PAGE_BYTES
    assert fitting([largest] * 3, cursor_of) == 1


# --- the answers that the interface tests read -------------------------------------------------

# What changes from run to run wherever it stands, and what does so in a job alone: a case of an
# evaluation has a ``started_at`` of the log.
_ALWAYS: dict[str, Any] = {
    "created_at": "2026-01-01T00:00:00Z",
    "dataset_fingerprint": "0" * 64,
    "library_versions": {"pulse": "0.0.0", "python": "3.12.0", "polars": "1.0.0"},
    "request_id": "request",
    "next_cursor": "cursor",
}
_OF_A_JOB: dict[str, Any] = {
    "started_at": "2026-01-01T00:00:01Z",
    "finished_at": "2026-01-01T00:00:02Z",
}


def _fixed(value: Any, names: dict[str, str], key: str | None = None, job: bool = False) -> Any:
    """What changes from run to run, replaced by fixed values. ``names`` gives each ID of this
    run the same fixed ID wherever it stands. A rule's ID and a result's checksum follow from
    their content and stay."""
    if value is None:
        return None
    if key in _ALWAYS:
        return _ALWAYS[key]
    if job and key in _OF_A_JOB:
        return _OF_A_JOB[key]
    if key == "timings":
        return {name: None if spent is None else 1 for name, spent in value.items()}
    if isinstance(value, dict):
        of_job = "attempts" in value
        return {k: _fixed(v, names, k, of_job) for k, v in value.items()}
    if isinstance(value, list):
        return [_fixed(item, names, key) for item in value]
    if isinstance(value, str):
        for found, fixed in names.items():
            value = value.replace(found, fixed)
    return value


def fixed_ids(*found: str) -> dict[str, str]:
    """A fixed ID for each ID of this run, numbered in the order given."""
    return {
        one: f"00000000-0000-4000-8000-{number:012d}" for number, one in enumerate(found, start=1)
    }


def compare_recorded(answers: dict[str, Any], names: dict[str, str]) -> None:
    """Fail with the names of the answers that differ from the recorded ones, or that have no
    recorded file, after writing the new ones."""
    differing = []
    for name, answer in answers.items():
        found = _fixed(answer, names)
        recorded = RECORDED / f"{name}.json"
        if not recorded.exists() or json.loads(recorded.read_text(encoding="utf-8")) != found:
            WRITTEN_HERE.mkdir(parents=True, exist_ok=True)
            (WRITTEN_HERE / f"{name}.json").write_text(
                json.dumps(found, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
            )
            differing.append(name)
    assert differing == []


def test_the_recorded_answers_of_an_analysis_are_what_the_api_gives(
    env: Env,
    import_dataset: Import,  # noqa: F811
) -> None:
    """The committed ITSM log of 100 cases, with the setting ``recorded``. On a difference the new
    answers are written to ``dist/organization-responses/`` for the engineer to review and
    copy."""
    dataset = imported(import_dataset, "itsm-small")
    pending = request(env, dataset).json()
    assert run(env, pending["id"]) is Outcome.COMPLETED
    completed = get(env, JOB, job_id=pending["id"])
    of = completed["outcome_id"]
    resources = get(env, RESOURCES, result_id=of)
    pairs = get(env, PAIRS, result_id=of)
    first = next(pair for pair in pairs["items"] if pair["handovers_ab"])
    giver, receiver = first["a"]["number"], first["b"]["number"]
    cases = get(env, CASES, {"limit": 5}, result_id=of)
    case_id = cases["items"][0]["case_id"]
    failing_dataset = imported(import_dataset, "itsm-small", "json")
    failing = requested(env, failing_dataset)
    under = env.settings.model_copy(update={"organization_max_resources": 1})
    assert run(env, failing, under) is Outcome.FAILED
    with environment(
        env.settings.model_copy(update={"organization_max_events": 1}), env.engine
    ) as limited:
        too_large = request(limited, dataset).json()
    answers = {
        "analysis-job-pending": pending,
        "analysis-job-completed": completed,
        "analysis-job-failed": get(env, JOB, job_id=failing),
        "analysis-dataset-too-large": too_large,
        "analyses-of-dataset": get(env, ANALYSES, dataset_id=dataset),
        "analysis": get(env, RESULT, result_id=of),
        "resources": resources,
        "pairs": pairs,
        "cases": cases,
        "cases-with-handover": get(
            env, CASES, {"pair_class": "handover", "limit": 5}, result_id=of
        ),
        "cases-unattributed-step": get(
            env, CASES, {"unattributed_step": True, "limit": 5}, result_id=of
        ),
        "case": get(env, CASES, {"case_id": case_id}, result_id=of),
        "handovers-of-case": get(env, HANDOVERS, {"case_id": case_id}, result_id=of),
        "handovers-from": get(env, HANDOVERS, {"from": giver, "limit": 5}, result_id=of),
        "handovers-to": get(env, HANDOVERS, {"to": receiver, "limit": 5}, result_id=of),
        "handovers-between": get(
            env, HANDOVERS, {"from": giver, "to": receiver, "limit": 5}, result_id=of
        ),
    }

    assert answers["analysis-job-failed"]["error"]["code"] == "too_many_resources"
    assert answers["analysis-dataset-too-large"]["type"] == f"{PROBLEM}dataset-too-large"
    for name in ("cases-with-handover", "handovers-from", "handovers-to", "handovers-between"):
        assert answers[name]["items"], name
    compare_recorded(
        answers, fixed_ids(str(dataset), pending["id"], failing, str(failing_dataset), of)
    )


def test_the_recorded_answers_of_an_order_that_is_not_recorded_are_what_the_api_gives(
    env: Env,
    import_dataset: Import,  # noqa: F811
) -> None:
    """The fixture ``returns``: one case has two resources at one instant."""
    dataset = of_fixture(import_dataset, "returns")
    of = analysed(env, dataset)["id"]
    answers = {
        "analysis-order-not-recorded": get(env, RESULT, result_id=of),
        "analyses-of-dataset-order-not-recorded": get(env, ANALYSES, dataset_id=dataset),
        "resources-order-not-recorded": get(env, RESOURCES, result_id=of),
        "pairs-order-not-recorded": get(env, PAIRS, result_id=of),
        "cases-order-not-recorded": get(env, CASES, result_id=of),
        "handovers-of-case-order-not-recorded": get(
            env, HANDOVERS, {"case_id": "C4"}, result_id=of
        ),
    }

    assert answers["analysis-order-not-recorded"]["neighbouring"]["order_not_recorded"] == {
        "pairs": 3,
        "cases": 1,
    }
    compare_recorded(answers, fixed_ids(str(dataset), of))
