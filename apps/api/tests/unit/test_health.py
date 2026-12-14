import asyncio
from collections.abc import Callable, Iterator, Mapping
from typing import Any, Protocol

import pytest
from fastapi.testclient import TestClient

from pulse import __version__
from pulse.config import Settings
from pulse.health import Probe, SchemaMismatchError, expected_schema_heads, get_probes
from pulse.main import create_app


class ClientFactory(Protocol):
    def __call__(self, probes: Mapping[str, Probe], **overrides: Any) -> TestClient: ...


async def passing() -> None:
    return None


@pytest.fixture
def client_with(make_settings: Callable[..., Settings]) -> Iterator[ClientFactory]:
    clients: list[TestClient] = []

    def factory(probes: Mapping[str, Probe], **overrides: Any) -> TestClient:
        app = create_app(make_settings(**overrides))
        app.dependency_overrides[get_probes] = lambda: probes
        client = TestClient(app)
        client.__enter__()  # runs the lifespan, as a real server would
        clients.append(client)
        return client

    yield factory
    for client in clients:
        client.__exit__(None, None, None)


def test_liveness_touches_no_dependency(client_with: ClientFactory) -> None:
    async def must_not_run() -> None:
        raise AssertionError

    response = client_with({"database": must_not_run}).get("/health/live")

    assert response.status_code == 200
    assert response.json() == {"status": "alive", "version": __version__}


def test_ready_when_every_check_passes(client_with: ClientFactory) -> None:
    response = client_with({"database": passing, "redis": passing}).get("/health/ready")

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ready"
    assert body["version"] == __version__
    assert body["environment"] == "test"
    assert [(check["name"], check["status"]) for check in body["checks"]] == [
        ("database", "pass"),
        ("redis", "pass"),
    ]
    assert all("detail" not in check or check["detail"] is None for check in body["checks"])


def test_a_failing_check_yields_503_without_leaking_the_error(
    client_with: ClientFactory,
) -> None:
    async def refused() -> None:
        msg = 'connection to server at "db.internal" (10.0.0.7), user "admin" failed'
        raise ConnectionError(msg)

    response = client_with({"database": refused, "redis": passing}).get("/health/ready")

    assert response.status_code == 503
    body = response.json()
    assert body["status"] == "not_ready"
    database = body["checks"][0]
    assert database == {
        "name": "database",
        "status": "fail",
        "duration_ms": database["duration_ms"],
        "detail": "unavailable",
    }
    assert "db.internal" not in response.text
    assert body["checks"][1]["status"] == "pass"


def test_a_hanging_check_times_out(client_with: ClientFactory) -> None:
    async def hangs() -> None:
        await asyncio.sleep(10)

    client = client_with({"redis": hangs}, readiness_timeout_seconds=0.05)
    response = client.get("/health/ready")

    assert response.status_code == 503
    assert response.json()["checks"][0]["detail"] == "timed out after 0.05s"


def test_an_outdated_schema_is_reported_precisely(client_with: ClientFactory) -> None:
    async def behind() -> None:
        msg = "schema at revision none; this build expects abc123"
        raise SchemaMismatchError(msg)

    response = client_with({"migrations": behind}).get("/health/ready")

    assert response.status_code == 503
    assert response.json()["checks"][0]["detail"] == (
        "schema at revision none; this build expects abc123"
    )


def test_checks_run_concurrently(client_with: ClientFactory) -> None:
    # `first` can only finish once `second` has started. Run one after the other,
    # `first` would wait for the full timeout and fail.
    second_started = asyncio.Event()

    async def first() -> None:
        await second_started.wait()

    async def second() -> None:
        second_started.set()

    client = client_with({"first": first, "second": second}, readiness_timeout_seconds=1)
    response = client.get("/health/ready")

    assert response.status_code == 200


def test_the_migration_history_has_exactly_one_head() -> None:
    assert len(expected_schema_heads()) == 1
