"""Reference models against real PostgreSQL: import, refusals, identity, list, deletion, the
table's constraints, demo mode and the contract (ADR-0044).

Expected values come from the hand fixtures in ``datasets/synthetic/conformance-fixtures``, never
from the program's own output.
"""

import asyncio
import hashlib
import json
import time
import traceback
import uuid
from collections.abc import Callable, Iterator
from concurrent.futures import Future, ThreadPoolExecutor, wait
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Connection, Engine, text
from sqlalchemy.exc import IntegrityError, OperationalError
from sqlalchemy.ext.asyncio import AsyncSession
from test_discovery import (  # noqa: F401  # fixtures and helpers shared with discovery
    MAPPING,
    SYNTHETIC,
    RecordingQueue,
    import_dataset,
)
from test_ingestion_api import ContractClient

from pulse.config import Mode, Settings
from pulse.leasing import Outcome
from pulse.main import create_app
from pulse.modules.conformance import service
from pulse.modules.conformance.api import get_conformance_queue
from pulse.modules.conformance.engine import Model, ModelLimits, read_document
from pulse.modules.conformance.pipeline import ConformancePipeline
from pulse.pagination import cursor_scope, encode_cursor

pytestmark = pytest.mark.integration

REPOSITORY = Path(__file__).resolve().parents[4]
FIXTURES = REPOSITORY / "datasets" / "synthetic" / "conformance-fixtures"
RECORDED = REPOSITORY / "apps" / "web" / "src" / "test" / "conformance"
WRITTEN_HERE = REPOSITORY / "dist" / "conformance-responses"

MODELS = "/api/v1/reference-models"
MODEL = "/api/v1/reference-models/{model_id}"
PROBLEM = "urn:pulse:problem:"
SECRET = "Secret-Activity-Name"  # noqa: S105  # a marker that no answer or log may hold
TINY = SYNTHETIC / "itsm-tiny" / "events.csv"


def fixtures(kind: str) -> list[str]:
    """The fixture folders whose expected values hold ``refused`` or ``model``."""
    return [
        folder.name
        for folder in sorted(FIXTURES.iterdir())
        if folder.is_dir() and kind in json.loads((folder / "expected.json").read_text())
    ]


def fixture(name: str) -> tuple[bytes, dict[str, Any]]:
    folder = FIXTURES / name
    return (folder / "model.json").read_bytes(), json.loads((folder / "expected.json").read_text())


def under_limits(settings: Settings, expected: dict[str, Any]) -> Settings:
    """The settings under which a fixture's document is read. Copied without validation: a
    fixture may use a field length below the setting's floor."""
    limits = expected.get("limits")
    if limits is None:
        return settings
    return settings.model_copy(
        update={
            "reference_model_max_bytes": limits["max_bytes"],
            "reference_model_max_blocks": limits["max_blocks"],
            "reference_model_max_depth": limits["max_depth"],
            "reference_model_max_states": limits["max_states"],
            "max_field_length": limits["max_field_length"],
        }
    )


def document(model: object, name: str = "A model", extra: dict[str, int] | None = None) -> bytes:
    """A model document, with any ``extra`` top-level members that the format does not have."""
    body = {"format": "pulse-process-model", "version": 1, "name": name, "model": model}
    return json.dumps(body | (extra or {})).encode()


def sequence(*names: str) -> dict[str, Any]:
    return {"sequence": [{"activity": name} for name in names]}


def client_for(settings: Settings) -> Iterator[ContractClient]:
    with TestClient(create_app(settings)) as client:
        yield ContractClient(client)


@pytest.fixture
def api(ingestion_settings: Settings) -> Iterator[ContractClient]:
    yield from client_for(ingestion_settings)


@pytest.fixture
def demo_api(ingestion_settings: Settings) -> Iterator[ContractClient]:
    demo = ingestion_settings.model_copy(update={"mode": Mode.DEMO, "docs_enabled": False})
    yield from client_for(demo)


def post(api: ContractClient, body: bytes, **kwargs: Any) -> Any:
    return api.call("POST", MODELS, content=body, **kwargs)


def imported(api: ContractClient, body: bytes) -> dict[str, Any]:
    response = post(api, body)
    assert response.status_code in (200, 201), response.text
    answer: dict[str, Any] = response.json()
    return answer


def get(api: ContractClient, model_id: str) -> Any:
    return api.call("GET", MODEL, MODEL.format(model_id=model_id))


def delete(api: ContractClient, model_id: str, **kwargs: Any) -> Any:
    return api.call("DELETE", MODEL, MODEL.format(model_id=model_id), **kwargs)


def stored_rows(engine: Engine) -> int:
    with engine.connect() as connection:
        return int(connection.execute(text("SELECT count(*) FROM reference_model")).scalar_one())


# --- import and identity -----------------------------------------------------------------------


def test_an_import_stores_the_model_and_answers_where_it_is(
    api: ContractClient, sync_engine: Engine
) -> None:
    body, expected = fixture("itsm-incidents")
    wanted = expected["model"]
    checksum = hashlib.sha256(wanted["document"].encode()).hexdigest()

    response = post(api, body)

    assert response.status_code == 201, response.text
    answer = response.json()
    assert response.headers["location"] == f"{MODELS}/{answer['id']}"
    assert answer["id"] == str(uuid.uuid5(service.REFERENCE_MODEL_NAMESPACE, checksum))
    assert answer["checksum"] == checksum
    assert answer["submitted_sha256"] == hashlib.sha256(body).hexdigest()
    assert answer["name"] == "Incident management"
    assert answer["format_version"] == 1
    assert (answer["blocks"], answer["activities"]) == (15, 8)
    assert (answer["states"], answer["shortest_run"]) == (9, 5)
    assert answer["model"] == json.loads(wanted["document"])["model"]
    assert (answer["results"], answer["live_jobs"], answer["deletable"]) == (0, 0, True)
    assert get(api, answer["id"]).json() == answer
    with sync_engine.connect() as connection:
        stored = connection.execute(text("SELECT document FROM reference_model")).scalar_one()
    assert stored == wanted["document"]  # the canonical bytes, not what was sent


def test_the_same_content_is_the_stored_model_under_its_first_name(
    api: ContractClient, sync_engine: Engine
) -> None:
    first_body = document(sequence("A", "B"), "First name")
    first = imported(api, first_body)

    for body in (
        first_body,
        document(sequence("A", "B"), "Another name"),
        json.dumps(json.loads(first_body), indent=4).encode(),
    ):
        response = post(api, body)
        assert response.status_code == 200, response.text
        assert response.headers["location"] == f"{MODELS}/{first['id']}"
        assert response.json() == first  # the name and the submitted bytes of the first import
    assert stored_rows(sync_engine) == 1

    other = post(api, document(sequence("B", "A"), "First name"))
    assert other.status_code == 201
    assert other.json()["id"] != first["id"]


def _until_a_session_waits_for(engine: Engine, backend: int, pending: Future[Any]) -> None:
    """Return once a session waits for the transaction of ``backend``. The request must not be
    answered before that."""
    blocked = text(
        "SELECT count(*) FROM pg_stat_activity WHERE :backend = ANY(pg_blocking_pids(pid))"
    )
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        with engine.connect() as observer:
            if observer.execute(blocked, {"backend": backend}).scalar_one():
                return
        answered, _ = wait([pending], timeout=0.01)
        assert not answered, pending.result().text
    pytest.fail("the import never waited for the other transaction")


@pytest.mark.parametrize(("ending", "status"), [("commit", 200), ("rollback", 201)])
def test_an_import_waits_for_the_same_model_that_another_transaction_is_inserting(
    api: ContractClient, sync_engine: Engine, ending: str, status: int
) -> None:
    body, expected = fixture("itsm-incidents")
    wanted = expected["model"]
    checksum = hashlib.sha256(wanted["document"].encode()).hexdigest()
    model_id = service.model_id_for(checksum)

    # The connection closes before the pool is joined: a failure here cannot leave the request
    # waiting for a lock that nothing releases.
    with ThreadPoolExecutor(max_workers=1) as pool, sync_engine.connect() as other:
        backend = other.execute(text("SELECT pg_backend_pid()")).scalar_one()
        _insert_row(
            other,
            model_id,
            checksum=checksum,
            name="Stored by another",
            document=wanted["document"],
            submitted_sha256="0" * 64,
            counts=(
                wanted["blocks"],
                wanted["activities"],
                wanted["states"],
                wanted["shortest_run"],
            ),
        )
        pending = pool.submit(post, api, body)
        _until_a_session_waits_for(sync_engine, backend, pending)
        getattr(other, ending)()
        response = pending.result(timeout=30)

    assert response.status_code == status, response.text
    assert response.headers["location"] == f"{MODELS}/{model_id}"
    answer = response.json()
    stored_by = (
        ("Stored by another", "0" * 64)
        if ending == "commit"
        else (wanted["name"], hashlib.sha256(body).hexdigest())
    )
    assert (answer["name"], answer["submitted_sha256"]) == stored_by
    assert answer["model"] == json.loads(wanted["document"])["model"]
    assert stored_rows(sync_engine) == 1


def test_a_model_deleted_between_the_insert_and_the_read_is_stored_again(
    api: ContractClient, sync_engine: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    body = document(sequence("A"))
    model_id = imported(api, body)["id"]
    store = service._store
    created: list[bool] = []

    async def then_deleted(session: AsyncSession, model: Model, submitted_sha256: str) -> bool:
        created.append(await store(session, model, submitted_sha256))
        if len(created) == 1:  # another request deletes it before this one reads it
            with sync_engine.begin() as other:
                other.execute(text("DELETE FROM reference_model"))
        return created[-1]

    monkeypatch.setattr(service, "_store", then_deleted)

    response = post(api, body)

    assert response.status_code == 201, response.text
    assert response.json()["id"] == model_id
    assert created == [False, True]  # found stored, then stored by the second attempt
    assert stored_rows(sync_engine) == 1


def test_a_model_as_deep_as_the_setting_can_allow_is_imported_and_read(
    ingestion_settings: Settings,
) -> None:
    ceiling = 64  # the highest value of PULSE_REFERENCE_MODEL_MAX_DEPTH
    model: dict[str, Any] = {"activity": "A"}
    for level in range(ceiling - 1):
        model = {("sequence", "choice", "parallel")[level % 3]: [model]}
    deepest = ingestion_settings.model_copy(update={"reference_model_max_depth": ceiling})

    # The plain client: what is under test is the API's typed union at this depth.
    for api in client_for(deepest):
        created = api.client.post(MODELS, content=document(model))
        assert created.status_code == 201, created.text
        read = api.client.get(MODEL.format(model_id=created.json()["id"]))

    assert read.status_code == 200, read.text
    answer = read.json()
    assert answer["model"] == model
    assert (answer["blocks"], answer["activities"], answer["shortest_run"]) == (ceiling, 1, 1)


@pytest.mark.parametrize("name", fixtures("model"))
def test_an_accepted_fixture_is_stored_with_its_counts_and_canonical_document(
    ingestion_settings: Settings, sync_engine: Engine, name: str
) -> None:
    body, expected = fixture(name)
    wanted = expected["model"]

    for api in client_for(under_limits(ingestion_settings, expected)):
        answer = imported(api, body)

    assert answer["name"] == wanted["name"]
    assert answer["checksum"] == hashlib.sha256(wanted["document"].encode()).hexdigest()
    assert answer["model"] == json.loads(wanted["document"])["model"]
    counts = ("blocks", "activities", "states", "shortest_run")
    assert [answer[count] for count in counts] == [wanted[count] for count in counts]
    with sync_engine.connect() as connection:
        stored = connection.execute(text("SELECT document FROM reference_model")).scalar_one()
    assert stored == wanted["document"]


def test_a_document_is_read_off_the_event_loop(
    api: ContractClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    loops: list[bool] = []

    def reading(body: bytes, limits: ModelLimits) -> Any:
        try:
            asyncio.get_running_loop()
        except RuntimeError:
            loops.append(False)
        else:
            loops.append(True)
        return read_document(body, limits)

    monkeypatch.setattr(service, "read_document", reading)

    imported(api, document(sequence("A")))

    assert loops == [False]


# --- refusals ----------------------------------------------------------------------------------


@pytest.mark.parametrize("name", fixtures("refused"))
def test_a_refused_fixture_is_answered_with_its_rule_and_nothing_else(
    make_settings: Callable[..., Settings], name: str
) -> None:
    body, expected = fixture(name)
    refused = expected["refused"]

    # No database: a document is refused before anything is read or written.
    for api in client_for(under_limits(make_settings(), expected)):
        response = post(api, body)

    answer = response.json()
    if refused["rule"] == "too_large":  # rule 1 is the body limit of the path
        assert response.status_code == 413, response.text
        assert answer["type"] == f"{PROBLEM}body-too-large"
        assert "rule" not in answer
        assert str(refused["limit"]) in answer["detail"]
        return
    assert response.status_code == 422, response.text
    assert answer["type"] == f"{PROBLEM}reference-model-not-valid"
    members = ("rule", "limit", "exceeded", "count", "position")
    assert {member: answer[member] for member in members} == refused


def test_a_body_over_the_limit_is_refused_and_one_at_the_limit_is_read(
    api: ContractClient, ingestion_settings: Settings, sync_engine: Engine
) -> None:
    body = document(sequence("A"))
    at_limit = body + b" " * (ingestion_settings.reference_model_max_bytes - len(body))

    over = post(api, at_limit + b" ")

    assert over.status_code == 413
    assert over.json()["type"] == f"{PROBLEM}body-too-large"
    assert "rule" not in over.json()
    assert stored_rows(sync_engine) == 0
    assert post(api, at_limit).status_code == 201


@pytest.mark.parametrize(
    "body",
    [
        document({"activity": SECRET * 300}),
        document(sequence("A"), SECRET * 20),
        document(sequence("A"), extra={SECRET: 1}),
        document({SECRET: []}),
        f'{{"{SECRET}":{{"a":1,"a":2}}}}'.encode(),
        document(sequence("A")).replace(b"pulse-process-model", SECRET.encode()),
        f'{{"{SECRET}"'.encode(),
        document({"sequence": [{"activity": SECRET}, {"choice": []}]}),
    ],
    ids=[
        "activity-too-long",
        "name-too-long",
        "unknown-top-member",
        "unknown-block-member",
        "duplicate-inside-unknown",
        "other-format",
        "not-json",
        "empty-block-beside-it",
    ],
)
def test_no_refusal_and_no_log_line_holds_a_submitted_value(
    make_settings: Callable[..., Settings], capsys: pytest.CaptureFixture[str], body: bytes
) -> None:
    for api in client_for(make_settings()):
        response = post(api, body)

    assert response.status_code == 422, response.text
    assert SECRET not in response.text
    logged = capsys.readouterr()
    assert "http.request" in logged.out  # the lines were captured
    assert SECRET not in logged.out + logged.err


def test_an_import_that_cannot_be_stored_does_not_quote_the_document(
    api: ContractClient, sync_engine: Engine
) -> None:
    with sync_engine.begin() as connection:
        connection.execute(
            text(
                """
                CREATE FUNCTION refuse_insert() RETURNS trigger AS $$
                BEGIN RAISE EXCEPTION 'no insert'; END; $$ LANGUAGE plpgsql;
                CREATE TRIGGER refuse_insert BEFORE INSERT ON reference_model
                    FOR EACH ROW EXECUTE FUNCTION refuse_insert();
                """
            )
        )

    with pytest.raises(RuntimeError, match="could not be stored") as raised:
        post(api, document(sequence(SECRET), SECRET))

    assert SECRET not in "".join(traceback.format_exception(raised.value))


def test_a_store_that_fails_without_an_sqlstate_names_the_driver_error_and_nothing_else(
    api: ContractClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def lost(*_args: object, **_kwargs: object) -> None:
        raise OperationalError(f"INSERT {SECRET}", None, ConnectionResetError(SECRET))

    monkeypatch.setattr(AsyncSession, "scalar", lost)

    with pytest.raises(RuntimeError, match=r"\(no SQLSTATE, ConnectionResetError\)") as raised:
        post(api, document(sequence(SECRET), SECRET))

    assert SECRET not in "".join(traceback.format_exception(raised.value))


# --- the list ----------------------------------------------------------------------------------


def test_the_list_is_newest_first_and_follows_its_cursors(api: ContractClient) -> None:
    added = [
        imported(api, fixture(name)[0])
        for name in ("itsm-incidents", "onboarding-parallel", "parallel-three")
    ]
    newest_first = [model["id"] for model in reversed(added)]

    everything = api.call("GET", MODELS).json()

    assert [item["id"] for item in everything["items"]] == newest_first
    assert everything["next_cursor"] is None
    summary = [
        "id",
        "name",
        "format_version",
        "blocks",
        "activities",
        "states",
        "shortest_run",
        "checksum",
        "created_at",
    ]
    assert [sorted(item) for item in everything["items"]] == [sorted(summary)] * 3
    for item, model in zip(everything["items"], reversed(added), strict=True):
        assert item == {member: model[member] for member in summary}

    seen: list[str] = []
    cursor: str | None = None
    for _ in range(3):
        page = api.call(
            "GET", MODELS, params={"limit": 1, **({"cursor": cursor} if cursor else {})}
        ).json()
        seen.extend(item["id"] for item in page["items"])
        cursor = page["next_cursor"]
    assert seen == newest_first
    assert cursor is None


def test_models_of_one_instant_are_listed_by_id_and_none_is_left_out(
    api: ContractClient, sync_engine: Engine
) -> None:
    ids = sorted((uuid.uuid4() for _ in range(3)), reverse=True)
    for number, model_id in enumerate(ids):
        _insert(sync_engine, model_id, checksum=str(number) * 64)

    first = api.call("GET", MODELS, params={"limit": 2}).json()
    second = api.call("GET", MODELS, params={"limit": 2, "cursor": first["next_cursor"]}).json()

    listed = [item["id"] for item in first["items"] + second["items"]]
    assert listed == [str(model_id) for model_id in ids]
    assert second["next_cursor"] is None


@pytest.mark.parametrize(
    ("cursor", "problem"),
    [
        ("nonsense", "invalid-cursor"),
        (
            encode_cursor(["2026-01-01T00:00:00+00:00"], scope=cursor_scope("another/1")),
            "cursor-mismatch",
        ),
        (
            encode_cursor(
                ["2026-01-01T00:00:00", str(uuid.UUID(int=1))],
                scope=cursor_scope("reference-models/1"),
            ),
            "invalid-cursor",
        ),
        (
            encode_cursor(
                ["2026-01-01T00:00:00+00:00", 5], scope=cursor_scope("reference-models/1")
            ),
            "invalid-cursor",
        ),
    ],
    ids=["not-a-cursor", "of-another-list", "time-without-offset", "not-an-id"],
)
def test_a_cursor_that_this_list_did_not_issue_is_refused(
    api: ContractClient, cursor: str, problem: str
) -> None:
    response = api.call("GET", MODELS, params={"cursor": cursor})

    assert response.status_code == 400
    assert response.json()["type"] == f"{PROBLEM}{problem}"


def test_an_unknown_model_is_not_found(api: ContractClient) -> None:
    for response in (get(api, str(uuid.uuid4())), delete(api, str(uuid.uuid4()))):
        assert response.status_code == 404
        assert response.json()["type"] == f"{PROBLEM}reference-model-not-found"


# --- deletion ----------------------------------------------------------------------------------


def test_a_model_that_nothing_names_is_deleted_and_can_be_imported_again(
    api: ContractClient, sync_engine: Engine
) -> None:
    body = document(sequence("A", "B"))
    model_id = imported(api, body)["id"]

    response = delete(api, model_id)

    assert response.status_code == 204
    assert response.content == b""
    assert stored_rows(sync_engine) == 0
    assert get(api, model_id).status_code == 404
    again = post(api, body)
    assert again.status_code == 201
    assert again.json()["id"] == model_id  # the content names the model


@pytest.mark.parametrize(("results", "live_jobs"), [(1, 0), (0, 2)], ids=["result", "live-job"])
def test_a_model_that_a_result_or_a_live_job_names_is_not_deleted(
    api: ContractClient,
    sync_engine: Engine,
    ingestion_settings: Settings,
    import_dataset: Callable[..., uuid.UUID],  # noqa: F811
    results: int,
    live_jobs: int,
) -> None:
    model_id = imported(api, document(sequence("A")))["id"]
    queue = RecordingQueue()
    api.client.app.dependency_overrides[get_conformance_queue] = lambda: queue  # type: ignore[attr-defined]
    for number in range(results or live_jobs):  # one dataset per job
        dataset = import_dataset(TINY, f"named-{number}", MAPPING)
        requested = api.client.post(
            f"/api/v1/datasets/{dataset}/conformance", json={"model_id": model_id}
        )
        assert requested.status_code == 202, requested.text
    if results:  # a completed job is not live: what names the model is its result
        pipeline = ConformancePipeline(sync_engine, ingestion_settings)
        assert pipeline.run(queue.sent[0]) is Outcome.COMPLETED

    refused = delete(api, model_id)

    assert refused.status_code == 409
    answer = refused.json()
    assert answer["type"] == f"{PROBLEM}reference-model-in-use"
    assert (answer["results"], answer["live_jobs"]) == (results, live_jobs)
    assert stored_rows(sync_engine) == 1
    shown = get(api, model_id).json()
    assert (shown["results"], shown["live_jobs"], shown["deletable"]) == (results, live_jobs, False)


def test_a_model_is_locked_while_what_names_it_is_counted(
    api: ContractClient, sync_engine: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A publication locks the model ``FOR KEY SHARE`` (ADR-0046): it has to wait."""
    model_id = imported(api, document(sequence("A")))["id"]
    lock = text("SELECT 1 FROM reference_model FOR KEY SHARE NOWAIT")

    async def counted(_session: AsyncSession, _model_id: uuid.UUID) -> service.ModelUsage:
        with sync_engine.connect() as other, pytest.raises(OperationalError, match="lock"):
            other.execute(lock)
        return service.ModelUsage(results=0, live_jobs=0)

    monkeypatch.setattr(service, "_usage", counted)

    assert delete(api, model_id).status_code == 204


def test_a_deletion_that_cannot_lock_the_model_is_stopped_at_the_timeout(
    ingestion_settings: Settings, sync_engine: Engine
) -> None:
    impatient = ingestion_settings.model_copy(update={"provenance_timeout_ms": 200})
    for api in client_for(impatient):
        model_id = imported(api, document(sequence("A")))["id"]
        with sync_engine.connect() as other:
            other.execute(text("SELECT 1 FROM reference_model FOR KEY SHARE"))

            blocked = delete(api, model_id)

            other.rollback()
        assert blocked.status_code == 503
        assert blocked.json()["type"] == f"{PROBLEM}provenance-timeout"
        assert delete(api, model_id).status_code == 204


# --- the table ---------------------------------------------------------------------------------


def _insert(engine: Engine, model_id: uuid.UUID, *, checksum: str, version: int = 1) -> None:
    with engine.begin() as connection:
        _insert_row(connection, model_id, checksum=checksum, version=version)


def _insert_row(
    connection: Connection,
    model_id: uuid.UUID,
    *,
    checksum: str,
    version: int = 1,
    name: str = "x",
    document: str = "{}",
    submitted_sha256: str | None = None,
    counts: tuple[int, int, int, int] = (1, 1, 2, 1),
) -> None:
    """Insert a row in the connection's own transaction, which the caller ends."""
    blocks, activities, states, shortest_run = counts
    connection.execute(
        text(
            """
            INSERT INTO reference_model (id, name, format_version, document, checksum,
                submitted_sha256, blocks, activities, states, shortest_run, created_at)
            VALUES (:id, :name, :version, :document, :checksum, :submitted_sha256, :blocks,
                :activities, :states, :shortest_run, '2026-01-01T00:00:00+00:00')
            """
        ),
        {
            "id": model_id,
            "name": name,
            "version": version,
            "document": document,
            "checksum": checksum,
            "submitted_sha256": submitted_sha256 or checksum,
            "blocks": blocks,
            "activities": activities,
            "states": states,
            "shortest_run": shortest_run,
        },
    )


def test_a_stored_model_cannot_be_changed(api: ContractClient, sync_engine: Engine) -> None:
    imported(api, document(sequence("A")))

    for change in ("name = 'other'", "document = '{}'", "created_at = now()"):
        with pytest.raises(IntegrityError, match="immutable"), sync_engine.begin() as connection:
            connection.execute(text(f"UPDATE reference_model SET {change}"))  # noqa: S608


def test_the_table_refuses_another_format_version_and_a_second_checksum(
    sync_engine: Engine,
) -> None:
    with pytest.raises(IntegrityError, match="ck_reference_model_format_version"):
        _insert(sync_engine, uuid.uuid4(), checksum="1" * 64, version=2)
    _insert(sync_engine, uuid.uuid4(), checksum="1" * 64)
    with pytest.raises(IntegrityError, match="uq_reference_model_checksum"):
        _insert(sync_engine, uuid.uuid4(), checksum="1" * 64)


# --- who may write -----------------------------------------------------------------------------


def test_demo_mode_refuses_both_writes_and_serves_the_reads(
    api: ContractClient, demo_api: ContractClient, sync_engine: Engine
) -> None:
    model_id = imported(api, document(sequence("A")))["id"]

    for refused in (
        post(demo_api, document(sequence("B"))),
        delete(demo_api, model_id),
    ):
        assert refused.status_code == 403
        assert refused.json()["type"] == f"{PROBLEM}demo-read-only"
    assert stored_rows(sync_engine) == 1
    assert get(demo_api, model_id).status_code == 200
    assert [i["id"] for i in demo_api.call("GET", MODELS).json()["items"]] == [model_id]


def test_a_browser_on_another_site_can_neither_import_nor_delete(
    api: ContractClient, sync_engine: Engine
) -> None:
    model_id = imported(api, document(sequence("A")))["id"]
    elsewhere = {"origin": "https://evil.example"}

    for refused in (
        post(api, document(sequence("B")), headers=elsewhere),
        delete(api, model_id, headers=elsewhere),
    ):
        assert refused.status_code == 403
        assert refused.json()["type"] == f"{PROBLEM}cross-origin-write"
    assert stored_rows(sync_engine) == 1


# --- the answers that the interface tests read -------------------------------------------------

# A recorded refusal and the hand fixture whose document and limits give it.
RECORDED_REFUSALS = {
    "refused-not-json": "refused-not-json-cut-short",
    "refused-duplicate-member": "refused-duplicate-member",
    "refused-wrong-shape": "refused-block-two-kinds",
    "refused-unsupported-format": "refused-format-other",
    "refused-invalid-name": "refused-name-too-long",
    "refused-too-many-blocks": "refused-blocks-one-over",
    "refused-too-deep": "refused-block-too-deep",
    "refused-empty-repetition": "refused-empty-repetition",
    "refused-too-many-transitions": "refused-transitions",
    "refused-state-size": "refused-size-of-ten-branches",
}


def fixed(value: Any, key: str | None = None) -> Any:
    """What changes from run to run, replaced by fixed values: request IDs, cursors and times of
    creation. A model's ID follows from its content."""
    replaced = {
        "created_at": "2026-01-01T00:00:00Z",
        "request_id": "request",
        "next_cursor": "cursor",
    }
    if isinstance(value, dict):
        return {k: fixed(v, k) for k, v in value.items()}
    if isinstance(value, list):
        return [fixed(item, key) for item in value]
    return value if value is None else replaced.get(str(key), value)


def test_the_recorded_answers_are_what_the_api_gives(
    api: ContractClient, ingestion_settings: Settings
) -> None:
    """On a difference the new answers are written to ``dist/conformance-responses/`` for the
    engineer to review and copy."""
    itsm, _ = fixture("itsm-incidents")
    created = imported(api, itsm)
    imported(api, fixture("onboarding-parallel")[0])
    imported(api, fixture("parallel-three")[0])
    empty_choice = document({"sequence": [{"activity": "A"}, {"choice": []}]})
    fourteen = document({"parallel": [{"activity": f"T{n:02}"} for n in range(14)]})
    answers = {
        "model": get(api, created["id"]).json(),
        "model-list": api.call("GET", MODELS, params={"limit": 2}).json(),
        "model-list-all": api.call("GET", MODELS).json(),
        "refused-empty-block": post(api, empty_choice).json(),
        "refused-too-many-states": post(api, fourteen).json(),
        "refused-too-large": post(api, b" " * 300_000).json(),
    }
    for recorded, name in RECORDED_REFUSALS.items():
        body, expected = fixture(name)
        for limited in client_for(under_limits(ingestion_settings, expected)):
            answers[recorded] = post(limited, body).json()
        refused = expected["refused"]
        assert {member: answers[recorded][member] for member in refused} == refused, name

    differing = []
    for name, answer in answers.items():
        found = fixed(answer)
        path = RECORDED / f"{name}.json"
        if not path.exists() or json.loads(path.read_text()) != found:
            WRITTEN_HERE.mkdir(parents=True, exist_ok=True)
            (WRITTEN_HERE / f"{name}.json").write_text(
                json.dumps(found, indent=2, ensure_ascii=False) + "\n"
            )
            differing.append(name)
    assert differing == []
