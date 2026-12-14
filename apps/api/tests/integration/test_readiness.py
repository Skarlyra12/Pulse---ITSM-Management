"""Readiness against real PostgreSQL and Redis: the probes themselves, not fakes."""

from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text

from pulse.config import Settings
from pulse.health import expected_schema_heads
from pulse.main import create_app

pytestmark = pytest.mark.integration

ALEMBIC_INI = Path(__file__).parents[2] / "alembic.ini"
# Port 1 (tcpmux) is reserved and closed on any normal host: connections are refused.
UNREACHABLE_REDIS = "redis://127.0.0.1:1/0"


def _migrate(database_url: str) -> None:
    config = Config(str(ALEMBIC_INI))
    config.attributes["database_url"] = database_url
    command.upgrade(config, "head")


def _readiness(settings: Settings) -> tuple[int, dict[str, Any]]:
    with TestClient(create_app(settings)) as client:
        response = client.get("/health/ready")
    return response.status_code, response.json()


def _checks(body: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {check["name"]: check for check in body["checks"]}


def test_ready_against_a_migrated_database_and_live_redis(
    make_settings: Callable[..., Settings], empty_database_url: str, redis_url: str
) -> None:
    _migrate(empty_database_url)

    status, body = _readiness(make_settings(database_url=empty_database_url, redis_url=redis_url))

    assert status == 200, body
    assert body["status"] == "ready"
    checks = _checks(body)
    assert set(checks) == {"database", "migrations", "redis"}
    assert all(check["status"] == "pass" for check in checks.values())
    assert all(check["duration_ms"] > 0 for check in checks.values())


def test_not_ready_until_migrations_have_run(
    make_settings: Callable[..., Settings], empty_database_url: str, redis_url: str
) -> None:
    status, body = _readiness(make_settings(database_url=empty_database_url, redis_url=redis_url))

    assert status == 503
    checks = _checks(body)
    assert checks["database"]["status"] == "pass"
    assert checks["redis"]["status"] == "pass"
    (head,) = expected_schema_heads()
    assert checks["migrations"] == {
        "name": "migrations",
        "status": "fail",
        "duration_ms": checks["migrations"]["duration_ms"],
        "detail": f"schema at revision none; this build expects {head}",
    }


def test_not_ready_when_redis_is_unreachable(
    make_settings: Callable[..., Settings], empty_database_url: str
) -> None:
    _migrate(empty_database_url)

    status, body = _readiness(
        make_settings(database_url=empty_database_url, redis_url=UNREACHABLE_REDIS)
    )

    assert status == 503
    checks = _checks(body)
    assert checks["redis"]["status"] == "fail"
    assert checks["redis"]["detail"] == "unavailable"
    assert checks["database"]["status"] == "pass"
    assert checks["migrations"]["status"] == "pass"


def test_not_ready_when_the_schema_is_ahead_of_this_build(
    make_settings: Callable[..., Settings], empty_database_url: str, redis_url: str
) -> None:
    # Simulates an older image running after a newer migration has been applied.
    _migrate(empty_database_url)
    engine = create_engine(empty_database_url)
    with engine.begin() as connection:
        connection.execute(text("UPDATE alembic_version SET version_num = 'f00dfacefeed'"))
    engine.dispose()

    status, body = _readiness(make_settings(database_url=empty_database_url, redis_url=redis_url))

    assert status == 503
    (head,) = expected_schema_heads()
    assert _checks(body)["migrations"]["detail"] == (
        f"schema at revision f00dfacefeed; this build expects {head}"
    )
