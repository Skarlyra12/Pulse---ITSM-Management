"""Liveness and readiness endpoints.

* Liveness answers "is the process running?" and touches no dependency, so a database
  outage never gets a healthy API container restarted.
* Readiness answers "can this instance serve traffic?" It checks PostgreSQL, checks
  that the schema is at the latest Alembic revision, and checks Redis. All checks run
  concurrently, each with its own timeout.

Failure details exposed over HTTP are deliberately coarse ("unavailable",
"timed out"). The underlying exception, which can name hosts and users, goes only to
the server log, under the request ID.
"""

import asyncio
import time
from collections.abc import Awaitable, Callable, Mapping
from enum import StrEnum
from pathlib import Path
from typing import Annotated

import structlog
from alembic.config import Config
from alembic.script import ScriptDirectory
from fastapi import APIRouter, Depends, Request, Response, status
from pydantic import BaseModel, Field
from redis.asyncio import Redis
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from pulse import __version__
from pulse.config import Environment, Settings

logger = structlog.get_logger("pulse.health")

MIGRATIONS_DIR = Path(__file__).parent / "migrations"

Probe = Callable[[], Awaitable[None]]

_VERSION_TABLE_EXISTS = text("SELECT to_regclass('alembic_version') IS NOT NULL")
_CURRENT_REVISIONS = text("SELECT version_num FROM alembic_version")


class SchemaMismatchError(Exception):
    """The database is reachable but not at the revision this build expects.

    Raised when the schema is behind (a migration has not run) and also when it is
    ahead (an older build is running against a newer schema).
    """


class CheckStatus(StrEnum):
    PASS = "pass"  # noqa: S105  # a status label, not a password
    FAIL = "fail"


class ReadinessStatus(StrEnum):
    READY = "ready"
    NOT_READY = "not_ready"


class LivenessReport(BaseModel):
    status: str = Field(default="alive", examples=["alive"])
    version: str


class ComponentCheck(BaseModel):
    name: str = Field(examples=["database"])
    status: CheckStatus
    duration_ms: float = Field(description="Wall-clock time the check took.")
    detail: str | None = Field(default=None, description="Why the check failed, if it did.")


class ReadinessReport(BaseModel):
    status: ReadinessStatus
    version: str
    environment: Environment
    checks: list[ComponentCheck]


def expected_schema_heads() -> frozenset[str]:
    """The Alembic head revision(s) shipped with this build."""
    config = Config()
    config.set_main_option("script_location", str(MIGRATIONS_DIR))
    return frozenset(ScriptDirectory.from_config(config).get_heads())


def build_probes(
    engine: AsyncEngine, redis: Redis, expected_heads: frozenset[str]
) -> dict[str, Probe]:
    async def database() -> None:
        async with engine.connect() as connection:
            await connection.execute(text("SELECT 1"))

    async def migrations() -> None:
        # Read the version table directly: Alembic's MigrationContext logs two INFO lines
        # per call, which would flood the logs at probe frequency.
        async with engine.connect() as connection:
            has_version_table = await connection.scalar(_VERSION_TABLE_EXISTS)
            current = (
                frozenset(await connection.scalars(_CURRENT_REVISIONS))
                if has_version_table
                else frozenset()
            )
        if current != expected_heads:
            found = ", ".join(sorted(current)) or "none"
            wanted = ", ".join(sorted(expected_heads))
            msg = f"schema at revision {found}; this build expects {wanted}"
            raise SchemaMismatchError(msg)

    async def redis_ping() -> None:
        await redis.ping()

    return {"database": database, "migrations": migrations, "redis": redis_ping}


async def run_check(name: str, probe: Probe, timeout_seconds: float) -> ComponentCheck:
    started = time.perf_counter()
    detail: str | None = None
    try:
        async with asyncio.timeout(timeout_seconds):
            await probe()
    except TimeoutError:
        detail = f"timed out after {timeout_seconds:g}s"
    except SchemaMismatchError as exc:
        detail = str(exc)
    except Exception:  # any probe failure means "not ready", never a 500
        logger.warning("readiness.check_failed", check=name, exc_info=True)
        detail = "unavailable"
    return ComponentCheck(
        name=name,
        status=CheckStatus.FAIL if detail else CheckStatus.PASS,
        duration_ms=round((time.perf_counter() - started) * 1000, 2),
        detail=detail,
    )


def get_settings_from_app(request: Request) -> Settings:
    settings: Settings = request.app.state.settings
    return settings


def get_probes(request: Request) -> Mapping[str, Probe]:
    probes: Mapping[str, Probe] = request.app.state.readiness_probes
    return probes


router = APIRouter(prefix="/health", tags=["health"])


@router.get("/live", summary="Liveness probe")
async def live() -> LivenessReport:
    return LivenessReport(version=__version__)


@router.get(
    "/ready",
    summary="Readiness probe",
    responses={
        status.HTTP_503_SERVICE_UNAVAILABLE: {
            "model": ReadinessReport,
            "description": "At least one dependency check failed.",
        }
    },
)
async def ready(
    response: Response,
    settings: Annotated[Settings, Depends(get_settings_from_app)],
    probes: Annotated[Mapping[str, Probe], Depends(get_probes)],
) -> ReadinessReport:
    checks = await asyncio.gather(
        *(
            run_check(name, probe, settings.readiness_timeout_seconds)
            for name, probe in probes.items()
        )
    )
    is_ready = all(check.status is CheckStatus.PASS for check in checks)
    if not is_ready:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return ReadinessReport(
        status=ReadinessStatus.READY if is_ready else ReadinessStatus.NOT_READY,
        version=__version__,
        environment=settings.environment,
        checks=list(checks),
    )
