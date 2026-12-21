"""Process discovery against real PostgreSQL: API, provenance, identity, concurrency,
fencing, deletion races and limits (ADR-0017 to ADR-0022)."""

import asyncio
import json
import threading
import uuid
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, func, select, text, update
from sqlalchemy.exc import DBAPIError, OperationalError
from sqlalchemy.orm import Session
from test_ingestion_api import ContractClient

from pulse.config import Settings
from pulse.database import create_engine as create_async_engine
from pulse.database import create_sessionmaker, create_sync_engine
from pulse.leasing import Outcome
from pulse.main import create_app
from pulse.modules.discovery import pipeline as discovery_pipeline
from pulse.modules.discovery import service, tasks
from pulse.modules.discovery.api import get_discovery_queue
from pulse.modules.discovery.engine import DiscoveryConfig, discover_ordered
from pulse.modules.discovery.jobs import JOBS, claim
from pulse.modules.discovery.models import (
    DiscoveryJob,
    DiscoveryStatus,
    ModelActivity,
    ModelTransition,
    ProcessModel,
)
from pulse.modules.discovery.pipeline import DiscoveryPipeline
from pulse.modules.event_logs.service import ProvenanceTimeoutError, read_trace_events
from pulse.modules.ingestion.models import IngestionJob
from pulse.modules.ingestion.pipeline import IngestionPipeline
from pulse.pagination import cursor_scope, encode_cursor

pytestmark = pytest.mark.integration

REPOSITORY = Path(__file__).resolve().parents[4]
FIXTURES = REPOSITORY / "datasets" / "synthetic" / "dfg-fixtures"
SYNTHETIC = REPOSITORY / "datasets" / "synthetic"
MAPPING = {
    "case_id": "case_id",
    "activity": "activity",
    "timestamp": "timestamp",
    "lifecycle": "lifecycle",
}
BRIEF_CHECKSUM = "9e401b0643a7002f40854bc9841b7161714b84df4a44ffa1c705e617b845fe49"
Submit = Callable[..., uuid.UUID]


class InlineDiscoveryQueue:
    """Runs the discovery job immediately, in-process, as a worker would."""

    def __init__(self, settings: Settings) -> None:
        self.engine = create_sync_engine(settings)
        self.settings = settings
        self.sent: list[uuid.UUID] = []

    def enqueue(self, job_id: uuid.UUID) -> None:
        self.sent.append(job_id)
        DiscoveryPipeline(self.engine, self.settings).run(job_id)


class RecordingQueue:
    def __init__(self) -> None:
        self.sent: list[uuid.UUID] = []

    def enqueue(self, job_id: uuid.UUID) -> None:
        self.sent.append(job_id)


@pytest.fixture
def import_dataset(
    sync_engine: Engine, ingestion_settings: Settings, submit_job: Submit
) -> Callable[..., uuid.UUID]:
    def run(path: Path, name: str, mapping: dict[str, Any] | None = None) -> uuid.UUID:
        job_id = submit_job(path, {"dataset_name": name, "mapping": mapping or MAPPING})
        IngestionPipeline(sync_engine, ingestion_settings).run(job_id)
        with Session(sync_engine) as session:
            job = session.get(IngestionJob, job_id)
            assert job is not None
            assert job.dataset_id is not None, job.error_detail
            return job.dataset_id

    return run


@pytest.fixture
def queue(ingestion_settings: Settings) -> Iterator[InlineDiscoveryQueue]:
    inline = InlineDiscoveryQueue(ingestion_settings)
    yield inline
    inline.engine.dispose()


def _client(settings: Settings, queue: Any) -> Iterator[ContractClient]:
    app = create_app(settings)
    app.dependency_overrides[get_discovery_queue] = lambda: queue
    with TestClient(app) as client:
        yield ContractClient(client)


@pytest.fixture
def api(ingestion_settings: Settings, queue: InlineDiscoveryQueue) -> Iterator[ContractClient]:
    yield from _client(ingestion_settings, queue)


def _discover(api: ContractClient, dataset_id: uuid.UUID, **body: Any) -> Any:
    return api.call(
        "POST",
        "/api/v1/datasets/{dataset_id}/discoveries",
        f"/api/v1/datasets/{dataset_id}/discoveries",
        json=body,
    )


def assert_not_echoed(problem: Any, value: object, path: str) -> None:
    """Assert a problem document does not echo ``value`` in any field that could carry it.

    ``instance`` (the request path, which holds a random ID) and ``request_id`` (random) are
    left out of the substring check: a random hex string can contain a short value by chance.
    ``instance`` is checked for equality with the requested path instead.
    """
    body = problem.json()
    assert body["instance"] == path
    for field, content in body.items():
        if field not in ("instance", "request_id"):
            assert str(value) not in json.dumps(content), field


class _FakeProblem:
    def __init__(self, body: dict[str, Any]) -> None:
        self._body = body

    def json(self) -> dict[str, Any]:
        return self._body


def test_the_echo_check_ignores_a_random_id_but_still_sees_an_echoed_value() -> None:
    # an ID built to contain "-1" and "2147483648", as a random one does in about 1 run in 8
    path = "/api/v1/analytics/0a1b2c3d-1e2f-4a5b-8c9d-2147483648ab/cases"
    clean = {
        "type": "urn:pulse:problem:invalid-cursor",
        "title": "Invalid cursor",
        "status": 400,
        "instance": path,
        "request_id": "req-1-2147483648",
    }
    assert "-1" in json.dumps(clean)
    assert_not_echoed(_FakeProblem(clean), -1, path)
    assert_not_echoed(_FakeProblem(clean), 2**31, path)
    with pytest.raises(AssertionError):  # the value is echoed in the detail
        assert_not_echoed(_FakeProblem({**clean, "detail": "bad value -1"}), -1, path)
    with pytest.raises(AssertionError):  # the problem points at another path
        assert_not_echoed(_FakeProblem(clean), -1, path + "x")


def _all(api: ContractClient, template: str, path: str, **params: Any) -> list[dict[str, Any]]:
    """Every item of a paginated endpoint, two at a time, so cursors are exercised."""
    items: list[dict[str, Any]] = []
    cursor = None
    while True:
        query = {"limit": 2, **params, **({"cursor": cursor} if cursor else {})}
        page = api.call("GET", template, path, params=query).json()
        items += page["items"]
        cursor = page["next_cursor"]
        if cursor is None:
            return items


def _expected(name: str, projection: str = "activity_lifecycle") -> dict[str, Any]:
    document = json.loads((FIXTURES / name / "expected.json").read_text())
    expected: dict[str, Any] = document["expected"][projection]
    return expected


# --- the API, end to end --------------------------------------------------------------------


def test_the_briefs_example_through_the_api(
    api: ContractClient, import_dataset: Callable[..., uuid.UUID]
) -> None:
    dataset = import_dataset(FIXTURES / "four-incidents" / "events.csv", "incidents")

    created = _discover(api, dataset)
    assert created.status_code == 202
    job = api.call("GET", "/api/v1/discoveries/{job_id}", created.headers["Location"]).json()
    assert job["status"] == "completed", job["error"]
    assert set(job["timings"]) >= {"retrieval_ms", "ordering_ms", "algorithm_ms", "persistence_ms"}

    model_id = job["model_id"]
    model = api.call("GET", "/api/v1/models/{model_id}", f"/api/v1/models/{model_id}").json()
    assert (model["events"], model["cases"], model["activities"], model["transitions"]) == (
        15,
        4,
        4,
        5,
    )
    assert (model["start_activities"], model["end_activities"]) == (1, 1)
    assert model["checksum"] == BRIEF_CHECKSUM  # the same bytes as the engine on its own
    assert model["current"] is True

    activities = _all(
        api, "/api/v1/models/{model_id}/activities", f"/api/v1/models/{model_id}/activities"
    )
    assert [(a["activity"], a["occurrences"], a["rank"]) for a in activities] == [
        ("Assign", 5, 1),
        ("Open", 4, 2),
        ("Resolve", 4, 3),
        ("Escalate", 2, 4),
    ]
    transitions = _all(
        api, "/api/v1/models/{model_id}/transitions", f"/api/v1/models/{model_id}/transitions"
    )
    assert sum(t["occurrences"] for t in transitions) == 11
    assert {
        (t["source"]["activity"], t["target"]["activity"]): t["occurrences"] for t in transitions
    } == {
        ("Open", "Assign"): 4,
        ("Assign", "Resolve"): 3,
        ("Assign", "Escalate"): 2,
        ("Escalate", "Resolve"): 1,
        ("Escalate", "Assign"): 1,
    }
    starts = api.call(
        "GET",
        "/api/v1/models/{model_id}/activities",
        f"/api/v1/models/{model_id}/activities",
        params={"boundary": "start"},
    ).json()["items"]
    assert [a["activity"] for a in starts] == ["Open"]
    assign = activities[0]
    single = api.call(
        "GET",
        "/api/v1/models/{model_id}/activities/{node_id}",
        f"/api/v1/models/{model_id}/activities/{assign['id']}",
    ).json()
    assert single == assign
    edge = transitions[0]
    assert (
        api.call(
            "GET",
            "/api/v1/models/{model_id}/transitions/{edge_id}",
            f"/api/v1/models/{model_id}/transitions/{edge['id']}",
        ).json()
        == edge
    )
    listed = api.call(
        "GET", "/api/v1/datasets/{dataset_id}/models", f"/api/v1/datasets/{dataset}/models"
    )
    assert [m["id"] for m in listed.json()] == [model_id]


def test_an_identical_request_returns_the_existing_model(
    api: ContractClient, queue: InlineDiscoveryQueue, import_dataset: Callable[..., uuid.UUID]
) -> None:
    dataset = import_dataset(FIXTURES / "four-incidents" / "events.csv", "incidents")
    first = _discover(api, dataset).json()

    again = _discover(api, dataset, projection="activity_lifecycle")
    other = _discover(api, dataset, projection="activity")

    assert again.status_code == 200
    assert again.json()["id"] == first["id"]
    assert other.status_code == 202
    assert other.json()["model_id"] != first["model_id"]
    assert len(queue.sent) == 2  # computed once per configuration


@pytest.mark.parametrize("name", sorted(path.name for path in FIXTURES.iterdir() if path.is_dir()))
def test_stored_models_reproduce_the_hand_calculated_graphs_and_their_checksums(
    name: str,
    api: ContractClient,
    import_dataset: Callable[..., uuid.UUID],
    ingestion_settings: Settings,
) -> None:
    dataset = import_dataset(FIXTURES / name / "events.csv", name)
    for projection in json.loads((FIXTURES / name / "expected.json").read_text())["expected"]:
        model_id = _discover(api, dataset, projection=projection).json()["model_id"]
        expected = _expected(name, projection)
        activities = _all(
            api, "/api/v1/models/{model_id}/activities", f"/api/v1/models/{model_id}/activities"
        )
        transitions = _all(
            api, "/api/v1/models/{model_id}/transitions", f"/api/v1/models/{model_id}/transitions"
        )

        assert {
            (a["activity"], a["lifecycle"]): (a["occurrences"], a["cases"], a["starts"], a["ends"])
            for a in activities
        } == {
            (n["activity"], n["lifecycle"]): (n["occurrences"], n["cases"], n["starts"], n["ends"])
            for n in expected["nodes"]
        }
        assert {
            (
                (t["source"]["activity"], t["source"]["lifecycle"]),
                (t["target"]["activity"], t["target"]["lifecycle"]),
            ): (t["occurrences"], t["cases"])
            for t in transitions
        } == {
            (tuple(e["source"]), tuple(e["target"])): (e["occurrences"], e["cases"])
            for e in expected["edges"]
        }
        assert (
            asyncio.run(_stored_checksum(ingestion_settings, uuid.UUID(model_id)))
            == (
                api.call("GET", "/api/v1/models/{model_id}", f"/api/v1/models/{model_id}").json()[
                    "checksum"
                ]
            )
        )


async def _stored_checksum(settings: Settings, model_id: uuid.UUID) -> str:
    engine = create_async_engine(settings)
    try:
        async with create_sessionmaker(engine)() as session:
            return (await service.stored_graph(session, model_id)).checksum()
    finally:
        await engine.dispose()


# --- provenance -----------------------------------------------------------------------------


@pytest.mark.parametrize(
    "name", ["four-incidents", "self-loops-and-rework", "ties-and-source-order", "lifecycle"]
)
@pytest.mark.parametrize("projection", ["activity_lifecycle", "activity"])
def test_provenance_accounts_for_every_count(
    name: str, projection: str, api: ContractClient, import_dataset: Callable[..., uuid.UUID]
) -> None:
    dataset = import_dataset(FIXTURES / name / "events.csv", name)
    model_id = _discover(api, dataset, projection=projection).json()["model_id"]
    base = f"/api/v1/models/{model_id}"

    for activity in _all(api, "/api/v1/models/{model_id}/activities", f"{base}/activities"):
        node = activity["id"]
        events = _all(
            api,
            "/api/v1/models/{model_id}/activities/{node_id}/events",
            f"{base}/activities/{node}/events",
        )
        cases = _all(
            api,
            "/api/v1/models/{model_id}/activities/{node_id}/cases",
            f"{base}/activities/{node}/cases",
        )
        assert len(events) == activity["occurrences"]
        assert {event["activity"] for event in events} == {activity["activity"]}
        if projection == "activity_lifecycle":
            assert {event["lifecycle"] for event in events} == {activity["lifecycle"]}
        assert len(cases) == activity["cases"]
        assert sum(case["count"] for case in cases) == activity["occurrences"]

    for transition in _all(api, "/api/v1/models/{model_id}/transitions", f"{base}/transitions"):
        edge = transition["id"]
        pairs = _all(
            api,
            "/api/v1/models/{model_id}/transitions/{edge_id}/pairs",
            f"{base}/transitions/{edge}/pairs",
        )
        cases = _all(
            api,
            "/api/v1/models/{model_id}/transitions/{edge_id}/cases",
            f"{base}/transitions/{edge}/cases",
        )
        assert len(pairs) == transition["occurrences"]
        assert len(cases) == transition["cases"]
        assert sum(case["count"] for case in cases) == transition["occurrences"]
        for pair in pairs:
            assert pair["source"]["case_id"] == pair["target"]["case_id"] == pair["case_id"]
            assert pair["source"]["activity"] == transition["source"]["activity"]
            assert pair["target"]["activity"] == transition["target"]["activity"]
            # The target directly follows the source in canonical order (same instant: by
            # source position).
            assert (pair["source"]["timestamp"], pair["source"]["source_sequence"]) < (
                pair["target"]["timestamp"],
                pair["target"]["source_sequence"],
            )


@pytest.mark.parametrize(
    "name", ["four-incidents", "self-loops-and-rework", "ties-and-source-order"]
)
def test_both_ends_drive_the_pair_query_to_the_same_pairs_in_the_same_order(
    name: str,
    api: ContractClient,
    import_dataset: Callable[..., uuid.UUID],
    ingestion_settings: Settings,
) -> None:
    """F-09: scanning the rarer end must not change the evidence, nor its order."""
    from pulse.modules.event_logs import service as event_logs  # noqa: PLC0415

    dataset = import_dataset(FIXTURES / name / "events.csv", name)
    model_id = uuid.UUID(_discover(api, dataset).json()["model_id"])

    async def pairs(drive_from: Any) -> dict[uuid.UUID, list[tuple[Any, Any]]]:
        engine = create_async_engine(ingestion_settings)
        found: dict[uuid.UUID, list[tuple[Any, Any]]] = {}
        try:
            async with create_sessionmaker(engine)() as session:
                edges = (
                    await session.scalars(
                        select(ModelTransition).where(ModelTransition.model_id == model_id)
                    )
                ).all()
                for edge in edges:
                    query = await service._transition(session, model_id, edge.edge_id)
                    after, collected = None, []
                    while True:  # one pair per page: every cursor is exercised
                        page, after = await event_logs.transition_pairs(
                            session, dataset, query.source, query.target, after=after,
                            limit=1, timeout_ms=5_000, drive_from=drive_from,
                        )  # fmt: skip
                        collected += [(p.source.event_id, p.target.event_id) for p in page]
                        if after is None:
                            break
                    found[edge.edge_id] = collected
        finally:
            await engine.dispose()
        return found

    from_source = asyncio.run(pairs("source"))
    from_target = asyncio.run(pairs("target"))

    assert from_source == from_target
    assert all(from_source.values())


def test_under_the_activity_projection_provenance_includes_every_lifecycle(
    api: ContractClient, import_dataset: Callable[..., uuid.UUID]
) -> None:
    dataset = import_dataset(FIXTURES / "lifecycle" / "events.csv", "orders")
    model_id = _discover(api, dataset, projection="activity").json()["model_id"]
    base = f"/api/v1/models/{model_id}"
    pick = next(
        a
        for a in _all(api, "/api/v1/models/{model_id}/activities", f"{base}/activities")
        if a["activity"] == "Pick goods"
    )

    events = _all(
        api,
        "/api/v1/models/{model_id}/activities/{node_id}/events",
        f"{base}/activities/{pick['id']}/events",
    )

    assert pick["lifecycle"] is None
    assert [event["lifecycle"] for event in events] == ["start", "complete"]


def test_a_slow_provenance_query_is_stopped_with_a_problem(
    ingestion_settings: Settings,
) -> None:
    from pulse.modules.event_logs import service as event_logs  # noqa: PLC0415

    async def run() -> None:
        engine = create_async_engine(ingestion_settings)
        try:
            async with create_sessionmaker(engine)() as session:
                await event_logs._bounded(session, 100, select(func.pg_sleep(1)))
        finally:
            await engine.dispose()

    with pytest.raises(ProvenanceTimeoutError):
        asyncio.run(run())


def test_unknown_models_elements_and_jobs_are_problems(
    api: ContractClient, import_dataset: Callable[..., uuid.UUID]
) -> None:
    dataset = import_dataset(FIXTURES / "four-incidents" / "events.csv", "incidents")
    model_id = _discover(api, dataset).json()["model_id"]
    missing = uuid.uuid4()

    responses = [
        api.call("GET", "/api/v1/discoveries/{job_id}", f"/api/v1/discoveries/{missing}"),
        api.call("GET", "/api/v1/models/{model_id}", f"/api/v1/models/{missing}"),
        api.call(
            "GET",
            "/api/v1/models/{model_id}/activities/{node_id}/events",
            f"/api/v1/models/{model_id}/activities/{missing}/events",
        ),
        api.call(
            "GET",
            "/api/v1/models/{model_id}/transitions/{edge_id}/pairs",
            f"/api/v1/models/{model_id}/transitions/{missing}/pairs",
        ),
        _discover(api, missing),
    ]
    bad_cursor = api.call(
        "GET",
        "/api/v1/models/{model_id}/activities",
        f"/api/v1/models/{model_id}/activities",
        params={"cursor": "not-a-cursor"},
    )
    unknown_field = _discover(api, dataset, projection="activity", extra=1)

    assert [response.status_code for response in responses] == [404] * 5
    assert bad_cursor.status_code == 400
    assert unknown_field.status_code == 422


@pytest.mark.parametrize("value", [2**31, 2**63, 2**64])
def test_a_forged_rank_cursor_is_refused_not_a_server_error(
    api: ContractClient, import_dataset: Callable[..., uuid.UUID], value: int
) -> None:
    dataset = import_dataset(FIXTURES / "four-incidents" / "events.csv", "a")
    model_id = _discover(api, dataset).json()["model_id"]
    for name, scope in (
        ("activities", cursor_scope("model-activities/1", model_id, None)),
        ("transitions", cursor_scope("model-transitions/1", model_id)),
    ):
        response = api.call(
            "GET",
            f"/api/v1/models/{{model_id}}/{name}",
            f"/api/v1/models/{model_id}/{name}",
            params={"cursor": encode_cursor([value], scope=scope)},
        )
        assert response.status_code == 400, (name, value, response.status_code)
        assert response.json()["type"] == "urn:pulse:problem:invalid-cursor"
        assert_not_echoed(response, value, f"/api/v1/models/{model_id}/{name}")


def test_cursors_are_refused_by_every_list_but_their_own(
    api: ContractClient, import_dataset: Callable[..., uuid.UUID]
) -> None:
    first = import_dataset(FIXTURES / "four-incidents" / "events.csv", "a")
    second = import_dataset(FIXTURES / "alternative-paths" / "events.csv", "b")
    model_a = _discover(api, first).json()["model_id"]
    model_b = _discover(api, second).json()["model_id"]
    activities = "/api/v1/models/{model_id}/activities"
    cursor = api.call(
        "GET", activities, f"/api/v1/models/{model_a}/activities", params={"limit": 2}
    ).json()["next_cursor"]
    events_cursor = api.call(
        "GET",
        "/api/v1/datasets/{dataset_id}/events",
        f"/api/v1/datasets/{first}/events",
        params={"limit": 2, "case_id": "INC-004"},
    ).json()["next_cursor"]

    misuses = [
        api.call(  # another list
            "GET",
            "/api/v1/models/{model_id}/transitions",
            f"/api/v1/models/{model_a}/transitions",
            params={"cursor": cursor},
        ),
        api.call(  # another model
            "GET", activities, f"/api/v1/models/{model_b}/activities", params={"cursor": cursor}
        ),
        api.call(  # another filter
            "GET",
            activities,
            f"/api/v1/models/{model_a}/activities",
            params={"cursor": cursor, "boundary": "start"},
        ),
        api.call(  # another case filter on the event list
            "GET",
            "/api/v1/datasets/{dataset_id}/events",
            f"/api/v1/datasets/{first}/events",
            params={"cursor": events_cursor, "case_id": "INC-001"},
        ),
    ]
    own = api.call(
        "GET", activities, f"/api/v1/models/{model_a}/activities", params={"cursor": cursor}
    )

    assert [response.status_code for response in misuses] == [400] * 4
    assert {response.json()["type"] for response in misuses} == {
        "urn:pulse:problem:cursor-mismatch"
    }
    assert own.status_code == 200


def test_identical_datasets_share_a_checksum_but_never_a_model_or_its_evidence(
    api: ContractClient, import_dataset: Callable[..., uuid.UUID]
) -> None:
    """Dataset, model and graph identities are three things (review finding F-07)."""
    first = import_dataset(FIXTURES / "four-incidents" / "events.csv", "first")
    second = import_dataset(FIXTURES / "four-incidents" / "events.csv", "second")
    model_a = _discover(api, first).json()["model_id"]
    request_b = _discover(api, second)

    assert request_b.status_code == 202  # computed for this dataset, not borrowed
    model_b = request_b.json()["model_id"]
    view_a, view_b = (
        api.call("GET", "/api/v1/models/{model_id}", f"/api/v1/models/{m}").json()
        for m in (model_a, model_b)
    )
    assert model_a != model_b
    assert view_a["checksum"] == view_b["checksum"]  # the same graph content
    assert view_a["dataset_fingerprint"] != view_b["dataset_fingerprint"]
    for dataset, model in ((first, model_a), (second, model_b)):
        listed = api.call(
            "GET", "/api/v1/datasets/{dataset_id}/models", f"/api/v1/datasets/{dataset}/models"
        ).json()
        assert [m["id"] for m in listed] == [model]

    def evidence(model: str) -> set[str]:
        activities = _all(
            api, "/api/v1/models/{model_id}/activities", f"/api/v1/models/{model}/activities"
        )
        return {
            event["event_id"]
            for activity in activities
            for event in _all(
                api,
                "/api/v1/models/{model_id}/activities/{node_id}/events",
                f"/api/v1/models/{model}/activities/{activity['id']}/events",
            )
        }

    events_a, events_b = evidence(model_a), evidence(model_b)
    assert len(events_a) == len(events_b) == 15
    assert events_a.isdisjoint(events_b)  # each model's evidence is its own dataset's events

    api.call("DELETE", "/api/v1/datasets/{dataset_id}", f"/api/v1/datasets/{first}")

    assert (
        api.call("GET", "/api/v1/models/{model_id}", f"/api/v1/models/{model_a}").status_code == 404
    )
    assert evidence(model_b) == events_b


# --- cross-format identity ------------------------------------------------------------------


@pytest.mark.parametrize("scenario", ["itsm", "o2c", "onboarding"])
def test_the_same_log_in_three_formats_gives_one_checksum(
    scenario: str, api: ContractClient, import_dataset: Callable[..., uuid.UUID]
) -> None:
    directory = SYNTHETIC / f"{scenario}-small"
    manifest = json.loads((directory / "manifest.json").read_text())
    checksums = set()
    for fmt in ("csv", "json", "xes"):
        mapping = manifest["mapping"]["xes" if fmt == "xes" else "csv_json"]
        dataset = import_dataset(directory / f"events.{fmt}", f"{scenario}-{fmt}", mapping)
        model_id = _discover(api, dataset).json()["model_id"]
        model = api.call("GET", "/api/v1/models/{model_id}", f"/api/v1/models/{model_id}").json()
        assert model["events"] == manifest["expected"]["events"]
        checksums.add(model["checksum"])

    assert len(checksums) == 1  # different datasets, one graph: identical canonical bytes


# --- concurrency, delivery and fencing ------------------------------------------------------


def test_concurrent_identical_requests_share_one_job(
    ingestion_settings: Settings, import_dataset: Callable[..., uuid.UUID], sync_engine: Engine
) -> None:
    dataset = import_dataset(FIXTURES / "four-incidents" / "events.csv", "incidents")
    queue = RecordingQueue()

    async def request() -> uuid.UUID:
        engine = create_async_engine(ingestion_settings)
        try:
            async with create_sessionmaker(engine)() as session:
                job, _created = await service.request_discovery(
                    session, ingestion_settings, queue, dataset, DiscoveryConfig()
                )
                return job.id
        finally:
            await engine.dispose()

    async def race() -> set[uuid.UUID]:
        return set(await asyncio.gather(*(request() for _ in range(8))))

    assert len(asyncio.run(race())) == 1
    assert len(queue.sent) == 1
    with Session(sync_engine) as session:
        assert session.scalar(select(func.count()).select_from(DiscoveryJob)) == 1


def _pending_job(
    settings: Settings, dataset: uuid.UUID, config: DiscoveryConfig | None = None
) -> uuid.UUID:
    async def run() -> uuid.UUID:
        engine = create_async_engine(settings)
        try:
            async with create_sessionmaker(engine)() as session:
                job, _ = await service.request_discovery(
                    session, settings, RecordingQueue(), dataset, config or DiscoveryConfig()
                )
                return job.id
        finally:
            await engine.dispose()

    return asyncio.run(run())


def _job(engine: Engine, job_id: uuid.UUID) -> DiscoveryJob | None:
    with Session(engine) as session:
        return session.get(DiscoveryJob, job_id)


def _model_count(engine: Engine) -> int:
    with Session(engine) as session:
        return int(session.scalar(select(func.count()).select_from(ProcessModel)) or 0)


def test_a_duplicate_delivery_is_skipped(
    ingestion_settings: Settings, import_dataset: Callable[..., uuid.UUID], sync_engine: Engine
) -> None:
    job_id = _pending_job(
        ingestion_settings, import_dataset(FIXTURES / "boundaries" / "events.csv", "b")
    )
    pipeline = DiscoveryPipeline(sync_engine, ingestion_settings)

    assert (pipeline.run(job_id), pipeline.run(job_id)) == (Outcome.COMPLETED, Outcome.SKIPPED)
    assert _model_count(sync_engine) == 1


class _TakenOver(DiscoveryPipeline):
    """Another attempt claims the job right after this one has read the events."""

    calls = 0

    def _heartbeat(self, job: Any) -> None:
        with self.engine.begin() as connection:
            connection.execute(
                update(DiscoveryJob).values(
                    lease_expires_at=func.now() - text("interval '1 second'")
                )
            )
            assert claim(connection, job.id, self.owner, 300) is not None  # same owner name
        super()._heartbeat(job)


def test_a_stale_attempt_never_publishes(
    ingestion_settings: Settings, import_dataset: Callable[..., uuid.UUID], sync_engine: Engine
) -> None:
    job_id = _pending_job(
        ingestion_settings, import_dataset(FIXTURES / "boundaries" / "events.csv", "b")
    )

    outcome = _TakenOver(sync_engine, ingestion_settings, owner="same").run(job_id)

    assert outcome is Outcome.SKIPPED
    job = _job(sync_engine, job_id)
    assert job is not None
    assert (job.status, job.attempts, job.model_id) == (DiscoveryStatus.RUNNING, 2, None)
    assert _model_count(sync_engine) == 0


def test_a_stage_that_outlasts_its_lease_is_fenced_at_publication(
    ingestion_settings: Settings,
    import_dataset: Callable[..., uuid.UUID],
    sync_engine: Engine,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """F-11: no heartbeat runs inside the algorithm; a takeover then must win."""
    job_id = _pending_job(
        ingestion_settings, import_dataset(FIXTURES / "four-incidents" / "events.csv", "i")
    )
    real = discover_ordered

    def slow(*args: Any, **kwargs: Any) -> Any:
        # The lease runs out while the algorithm works; another worker claims the job.
        with sync_engine.begin() as connection:
            connection.execute(
                update(DiscoveryJob).values(lease_expires_at=func.now() - text("interval '1 s'"))
            )
            assert claim(connection, job_id, "worker-b", 300) is not None
        return real(*args, **kwargs)

    monkeypatch.setattr(discovery_pipeline, "discover_ordered", slow)
    stale = DiscoveryPipeline(sync_engine, ingestion_settings, owner="worker-a").run(job_id)
    monkeypatch.setattr(discovery_pipeline, "discover_ordered", real)

    assert stale is Outcome.SKIPPED
    assert _model_count(sync_engine) == 0  # the stale attempt published nothing
    # Worker B dies too; its lease expires and a third attempt completes the job once.
    with sync_engine.begin() as connection:
        connection.execute(
            update(DiscoveryJob).values(lease_expires_at=func.now() - text("interval '1 s'"))
        )
    assert DiscoveryPipeline(sync_engine, ingestion_settings).run(job_id) is Outcome.COMPLETED
    job = _job(sync_engine, job_id)
    assert job is not None
    assert (job.status, job.attempts) == (DiscoveryStatus.COMPLETED, 3)
    assert _model_count(sync_engine) == 1


def test_a_transient_error_releases_the_job_for_the_retry(
    ingestion_settings: Settings,
    import_dataset: Callable[..., uuid.UUID],
    sync_engine: Engine,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    job_id = _pending_job(
        ingestion_settings, import_dataset(FIXTURES / "boundaries" / "events.csv", "b")
    )
    real = read_trace_events

    def flaky(*args: Any) -> Any:
        monkeypatch.setattr(discovery_pipeline, "read_trace_events", real)
        raise OperationalError("COPY", {}, Exception("connection reset"))

    monkeypatch.setattr(discovery_pipeline, "read_trace_events", flaky)
    with pytest.raises(OperationalError):
        DiscoveryPipeline(sync_engine, ingestion_settings).run(job_id)

    assert DiscoveryPipeline(sync_engine, ingestion_settings).run(job_id) is Outcome.COMPLETED


# --- deletion races -------------------------------------------------------------------------


def _delete_dataset(engine: Engine, dataset: uuid.UUID) -> None:
    with engine.begin() as connection:
        connection.execute(text("DELETE FROM dataset WHERE id = :id"), {"id": dataset})


def test_a_dataset_deleted_before_discovery_leaves_nothing(
    ingestion_settings: Settings, import_dataset: Callable[..., uuid.UUID], sync_engine: Engine
) -> None:
    dataset = import_dataset(FIXTURES / "boundaries" / "events.csv", "b")
    job_id = _pending_job(ingestion_settings, dataset)
    _delete_dataset(sync_engine, dataset)

    assert DiscoveryPipeline(sync_engine, ingestion_settings).run(job_id) is Outcome.SKIPPED
    assert _job(sync_engine, job_id) is None  # the job went with its dataset
    assert _model_count(sync_engine) == 0


class _DeletedMidway(DiscoveryPipeline):
    """The dataset is deleted while the events are being analysed."""

    dataset: uuid.UUID

    def _heartbeat(self, job: Any) -> None:
        _delete_dataset(self.engine, self.dataset)
        super()._heartbeat(job)


def test_a_dataset_deleted_during_discovery_leaves_no_model(
    ingestion_settings: Settings, import_dataset: Callable[..., uuid.UUID], sync_engine: Engine
) -> None:
    dataset = import_dataset(FIXTURES / "boundaries" / "events.csv", "b")
    job_id = _pending_job(ingestion_settings, dataset)
    pipeline = _DeletedMidway(sync_engine, ingestion_settings)
    pipeline.dataset = dataset

    assert pipeline.run(job_id) is Outcome.SKIPPED
    assert _model_count(sync_engine) == 0


class _DeletionWaits(DiscoveryPipeline):
    """A deletion arrives while the model is being published: it must wait, then cascade."""

    dataset: uuid.UUID
    deleter: threading.Thread | None = None

    def _publish(self, connection: Any, job: Any, graph: Any, checksum: str) -> uuid.UUID:
        self.deleter = threading.Thread(target=_delete_dataset, args=(self.engine, self.dataset))
        self.deleter.start()
        self.deleter.join(timeout=1)
        assert self.deleter.is_alive()  # blocked by the dataset lock held here
        return super()._publish(connection, job, graph, checksum)


def test_a_deletion_during_publication_waits_and_then_removes_the_model(
    ingestion_settings: Settings, import_dataset: Callable[..., uuid.UUID], sync_engine: Engine
) -> None:
    dataset = import_dataset(FIXTURES / "boundaries" / "events.csv", "b")
    job_id = _pending_job(ingestion_settings, dataset)
    pipeline = _DeletionWaits(sync_engine, ingestion_settings)
    pipeline.dataset = dataset

    assert pipeline.run(job_id) is Outcome.COMPLETED
    assert pipeline.deleter is not None
    pipeline.deleter.join(timeout=10)
    assert _model_count(sync_engine) == 0
    with Session(sync_engine) as session:
        assert session.scalar(select(func.count()).select_from(ModelActivity)) == 0


# --- limits, versions and guards ------------------------------------------------------------


def test_too_many_activities_fails_the_job_without_a_model(
    ingestion_settings: Settings, import_dataset: Callable[..., uuid.UUID], sync_engine: Engine
) -> None:
    settings = ingestion_settings.model_copy(update={"discovery_max_activities": 3})
    job_id = _pending_job(settings, import_dataset(FIXTURES / "four-incidents" / "events.csv", "i"))

    assert DiscoveryPipeline(sync_engine, settings).run(job_id) is Outcome.FAILED
    job = _job(sync_engine, job_id)
    assert job is not None
    assert job.error_code == "too_many_activities"
    assert job.error_detail == "4 distinct activities exceed the limit of 3"
    assert _model_count(sync_engine) == 0


def test_too_many_transitions_fails_the_job_without_a_model(
    ingestion_settings: Settings, import_dataset: Callable[..., uuid.UUID], sync_engine: Engine
) -> None:
    settings = ingestion_settings.model_copy(update={"discovery_max_transitions": 4})
    job_id = _pending_job(settings, import_dataset(FIXTURES / "four-incidents" / "events.csv", "i"))

    assert DiscoveryPipeline(sync_engine, settings).run(job_id) is Outcome.FAILED
    assert (_job(sync_engine, job_id) or DiscoveryJob()).error_code == "too_many_transitions"


def test_a_dataset_over_the_event_limit_is_refused_at_request_time(
    ingestion_settings: Settings,
    queue: InlineDiscoveryQueue,
    import_dataset: Callable[..., uuid.UUID],
) -> None:
    dataset = import_dataset(FIXTURES / "four-incidents" / "events.csv", "i")
    settings = ingestion_settings.model_copy(update={"discovery_max_events": 10})
    for api in _client(settings, queue):
        response = _discover(api, dataset)

        assert response.status_code == 422
        assert response.json()["type"] == "urn:pulse:problem:dataset-too-large"


def test_a_job_for_another_algorithm_version_fails_explicitly(
    ingestion_settings: Settings, import_dataset: Callable[..., uuid.UUID], sync_engine: Engine
) -> None:
    job_id = _pending_job(
        ingestion_settings, import_dataset(FIXTURES / "boundaries" / "events.csv", "b")
    )
    with sync_engine.begin() as connection:
        connection.execute(update(DiscoveryJob).values(algorithm_version="0.9.0"))

    assert DiscoveryPipeline(sync_engine, ingestion_settings).run(job_id) is Outcome.FAILED
    assert (_job(sync_engine, job_id) or DiscoveryJob()).error_code == "algorithm_version_mismatch"


def test_a_model_that_breaks_an_invariant_is_never_stored(
    ingestion_settings: Settings,
    import_dataset: Callable[..., uuid.UUID],
    sync_engine: Engine,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    job_id = _pending_job(
        ingestion_settings, import_dataset(FIXTURES / "boundaries" / "events.csv", "b")
    )
    monkeypatch.setattr(discovery_pipeline, "violations", lambda graph: ["edge sums are off"])

    assert DiscoveryPipeline(sync_engine, ingestion_settings).run(job_id) is Outcome.FAILED
    assert (_job(sync_engine, job_id) or DiscoveryJob()).error_code == "invariant_violation"
    assert _model_count(sync_engine) == 0


def test_stored_models_are_immutable(
    api: ContractClient, import_dataset: Callable[..., uuid.UUID], sync_engine: Engine
) -> None:
    _discover(api, import_dataset(FIXTURES / "boundaries" / "events.csv", "b"))

    for statement in (
        "UPDATE process_model SET events = 0",
        "UPDATE process_model_activity SET occurrences = 0",
        "UPDATE process_model_transition SET occurrences = 0",
    ):
        with pytest.raises(DBAPIError, match="immutable"), sync_engine.begin() as connection:
            connection.execute(text(statement))


# --- recovery and the Celery tasks ----------------------------------------------------------


def test_a_lost_discovery_message_is_handed_over_by_the_reconciler(
    ingestion_settings: Settings, import_dataset: Callable[..., uuid.UUID], sync_engine: Engine
) -> None:
    job_id = _pending_job(
        ingestion_settings, import_dataset(FIXTURES / "boundaries" / "events.csv", "b")
    )
    queue = RecordingQueue()

    pending, expired = JOBS.requeue_stale(sync_engine, queue, grace_seconds=0)

    assert (pending, expired, queue.sent) == (1, 0, [job_id])


@pytest.fixture
def task_env(
    monkeypatch: pytest.MonkeyPatch, sync_engine: Engine, ingestion_settings: Settings
) -> None:
    monkeypatch.setattr(tasks, "_engine", lambda: sync_engine)
    monkeypatch.setattr(tasks, "get_settings", lambda: ingestion_settings)


@pytest.mark.usefixtures("task_env")
def test_the_tasks_run_discovery_and_reconciliation(
    ingestion_settings: Settings,
    import_dataset: Callable[..., uuid.UUID],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    job_id = _pending_job(
        ingestion_settings, import_dataset(FIXTURES / "boundaries" / "events.csv", "b")
    )
    queue = RecordingQueue()
    monkeypatch.setattr(tasks, "DiscoveryQueue", lambda _app: queue)

    assert tasks.run_discovery.apply(args=(str(job_id),)).get() == "completed"
    assert tasks.run_discovery.apply(args=(str(job_id),)).get() == "skipped"
    assert tasks.reconcile_discovery.apply().get() == {"requeued_pending": 0, "requeued_expired": 0}


# --- graph views (Phase 03, ADR-0023) ----------------------------------------------------


def _graph(api: ContractClient, model_id: str, **params: int) -> Any:
    return api.call(
        "GET", "/api/v1/models/{model_id}/graph", f"/api/v1/models/{model_id}/graph", params=params
    )


def test_the_complete_view_is_the_whole_model_with_its_own_identities(
    api: ContractClient, import_dataset: Callable[..., uuid.UUID]
) -> None:
    dataset = import_dataset(FIXTURES / "four-incidents" / "events.csv", "incidents")
    model_id = _discover(api, dataset).json()["model_id"]

    view = _graph(api, model_id).json()
    again = _graph(api, model_id).json()
    activities = _all(
        api, "/api/v1/models/{model_id}/activities", f"/api/v1/models/{model_id}/activities"
    )

    assert view["complete"] is True
    assert view == again  # deterministic, including its identity
    assert view["model_checksum"] == BRIEF_CHECKSUM
    assert {a["id"] for a in view["activities"]} == {a["id"] for a in activities}
    counts = view["counts"]
    assert (counts["visible_activities"], counts["visible_transitions"]) == (4, 5)
    assert (counts["hidden_activities"], counts["hidden_transitions"]) == (0, 0)
    assert (counts["model_events"], counts["model_cases"]) == (15, 4)


def test_a_filtered_view_says_what_it_hides_and_keeps_global_counts(
    api: ContractClient, import_dataset: Callable[..., uuid.UUID]
) -> None:
    dataset = import_dataset(FIXTURES / "four-incidents" / "events.csv", "incidents")
    model_id = _discover(api, dataset).json()["model_id"]
    complete = _graph(api, model_id).json()

    view = _graph(api, model_id, min_activity_occurrences=3).json()

    assert view["complete"] is False
    assert view["view_id"] != complete["view_id"]
    assert view["filter"] == {"min_activity_occurrences": 3, "min_transition_occurrences": 1}
    assert view["counts"] == {
        "model_events": 15,
        "model_cases": 4,
        "total_activities": 4,
        "total_transitions": 5,
        "visible_activities": 3,
        "visible_transitions": 2,
        "hidden_activities": 1,
        "hidden_transitions": 3,
        "hidden_transitions_below_threshold": 0,
        "hidden_transitions_with_hidden_activity": 3,
    }
    by_name = {a["activity"]: a for a in view["activities"]}
    assert (by_name["Assign"]["occurrences"], by_name["Assign"]["hidden_incoming"]) == (5, 1)
    visible = {a["id"] for a in view["activities"]}
    assert all(t["source"] in visible and t["target"] in visible for t in view["transitions"])


def test_an_oversized_view_is_refused_with_a_filter_that_fits(
    ingestion_settings: Settings,
    queue: InlineDiscoveryQueue,
    import_dataset: Callable[..., uuid.UUID],
) -> None:
    dataset = import_dataset(FIXTURES / "four-incidents" / "events.csv", "incidents")
    small = ingestion_settings.model_copy(update={"graph_view_max_activities": 2})
    for api in _client(small, queue):
        model_id = _discover(api, dataset).json()["model_id"]

        refused = _graph(api, model_id)
        suggested = refused.json()["suggested_filter"]
        accepted = _graph(api, model_id, **suggested)

        assert refused.status_code == 422
        assert refused.json()["type"] == "urn:pulse:problem:graph-view-too-large"
        assert (refused.json()["visible_activities"], refused.json()["max_activities"]) == (4, 2)
        assert suggested == {"min_activity_occurrences": 5, "min_transition_occurrences": 1}
        assert (
            refused.json()["suggested_visible_activities"],
            refused.json()["suggested_visible_transitions"],
        ) == (1, 0)
        assert accepted.status_code == 200
        assert accepted.json()["counts"]["visible_activities"] == 1
        assert accepted.json()["budget"] == {"max_activities": 2, "max_transitions": 1_500}


def test_views_of_identical_datasets_are_distinct_and_hold_only_their_models_elements(
    api: ContractClient, import_dataset: Callable[..., uuid.UUID]
) -> None:
    first = import_dataset(FIXTURES / "four-incidents" / "events.csv", "first")
    second = import_dataset(FIXTURES / "four-incidents" / "events.csv", "second")
    model_a, model_b = (_discover(api, d).json()["model_id"] for d in (first, second))

    view_a, view_b = (
        _graph(api, m, min_transition_occurrences=2).json() for m in (model_a, model_b)
    )

    def own(model: str) -> set[str]:
        return {
            element["id"]
            for path in ("activities", "transitions")
            for element in _all(
                api, f"/api/v1/models/{{model_id}}/{path}", f"/api/v1/models/{model}/{path}"
            )
        }

    shown_a = {e["id"] for e in view_a["activities"] + view_a["transitions"]}
    shown_b = {e["id"] for e in view_b["activities"] + view_b["transitions"]}
    assert view_a["view_id"] != view_b["view_id"]  # the same filter on two models: two views
    assert view_a["counts"] == view_b["counts"]  # the same graph content
    assert shown_a <= own(model_a)
    assert shown_b <= own(model_b)
    # Element identities come from the graph's content (ADR-0019), so identical graphs share
    # them; the model in every path scopes them, and their evidence stays apart (F-07 test).
    assert shown_a == shown_b


def test_invalid_view_filters_are_problems(
    api: ContractClient, import_dataset: Callable[..., uuid.UUID]
) -> None:
    dataset = import_dataset(FIXTURES / "boundaries" / "events.csv", "b")
    model_id = _discover(api, dataset).json()["model_id"]
    path = f"/api/v1/models/{model_id}/graph"

    assert _graph(api, model_id, min_activity_occurrences=0).status_code == 422
    assert _graph(api, model_id, min_transition_occurrences=-1).status_code == 422
    assert _graph(api, model_id, min_transition_occurrences=2**31).status_code == 422
    # The rule the web applies to shared URLs and typed values (F-14): plain decimal digits.
    accepted = api.call(
        "GET",
        "/api/v1/models/{model_id}/graph",
        path,
        params={"min_activity_occurrences": "2147483647", "min_transition_occurrences": "7"},
    )
    assert accepted.status_code == 200
    assert accepted.json()["filter"] == {
        "min_activity_occurrences": 2**31 - 1,
        "min_transition_occurrences": 7,
    }
    for raw in ("abc", "1.5", "1e3", "05", "+5", " 5", "5 ", "5_000", "5.0", "", "\u0665"):
        refused = api.call(
            "GET", "/api/v1/models/{model_id}/graph", path, params={"min_activity_occurrences": raw}
        )
        assert refused.status_code == 422
        assert [e["location"] for e in refused.json()["errors"]] == [
            "query.min_activity_occurrences"
        ]
        # no database internals in the problem (the random IDs are left out: hex has no "s")
        assert all(
            "select" not in json.dumps(content).lower()
            for field, content in refused.json().items()
            if field not in ("instance", "request_id")
        )
    assert (
        api.call(
            "GET", "/api/v1/models/{model_id}/graph", f"/api/v1/models/{uuid.uuid4()}/graph"
        ).status_code
        == 404
    )
