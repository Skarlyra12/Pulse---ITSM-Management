"""Shared fixtures.

Unit tests never open a network connection. Integration tests (``-m integration``)
need the PostgreSQL and Redis services from ``compose.yaml`` (``make services``), or
the URLs in ``PULSE_TEST_DATABASE_URL`` and ``PULSE_TEST_REDIS_URL``.
"""

import os
import uuid
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import Engine, create_engine, text
from sqlalchemy.engine import make_url

# Read the integration targets, then remove every other PULSE_* variable so that a
# developer's shell or .env cannot change test behaviour.
TEST_DATABASE_ADMIN_URL = os.environ.get(
    "PULSE_TEST_DATABASE_URL", "postgresql+psycopg://pulse:pulse@127.0.0.1:5432/postgres"
)
TEST_REDIS_URL = os.environ.get("PULSE_TEST_REDIS_URL", "redis://127.0.0.1:6379/15")
for _name in [name for name in os.environ if name.startswith("PULSE_")]:
    del os.environ[_name]

# Unit tests point at addresses that are never contacted. Modules that build objects at
# import time (pulse.main, pulse.worker) read these.
UNIT_DATABASE_URL = "postgresql://pulse:pulse@127.0.0.1:5432/pulse_unit"
UNIT_REDIS_URL = "redis://127.0.0.1:6379/15"
os.environ.update(
    {
        "PULSE_ENVIRONMENT": "test",
        "PULSE_LOG_LEVEL": "INFO",
        "PULSE_LOG_FORMAT": "console",
        "PULSE_DATABASE_URL": UNIT_DATABASE_URL,
        "PULSE_REDIS_URL": UNIT_REDIS_URL,
    }
)

from pulse.config import Settings  # noqa: E402  # must follow the environment setup


@pytest.fixture
def make_settings() -> Callable[..., Settings]:
    """Build settings from explicit values only; the environment is not consulted."""

    def factory(**overrides: Any) -> Settings:
        values: dict[str, Any] = {
            "environment": "test",
            "database_url": UNIT_DATABASE_URL,
            "redis_url": UNIT_REDIS_URL,
        }
        values.update(overrides)
        return Settings.model_validate(values)

    return factory


@pytest.fixture
def empty_database_url() -> Iterator[str]:
    """A brand-new, empty PostgreSQL database, dropped after the test."""
    admin_url = make_url(TEST_DATABASE_ADMIN_URL).set(drivername="postgresql+psycopg")
    name = f"pulse_test_{uuid.uuid4().hex[:12]}"
    admin = create_engine(admin_url, isolation_level="AUTOCOMMIT")
    try:
        with admin.connect() as connection:
            connection.execute(text(f'CREATE DATABASE "{name}"'))
        yield admin_url.set(database=name).render_as_string(hide_password=False)
        with admin.connect() as connection:
            connection.execute(text(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)'))
    finally:
        admin.dispose()


@pytest.fixture
def redis_url() -> str:
    return TEST_REDIS_URL


# --- Phase 01: ingestion fixtures -------------------------------------------------------

REPOSITORY_ROOT = Path(__file__).resolve().parents[3]
DATASETS = REPOSITORY_ROOT / "datasets" / "synthetic"
NEGATIVE_FIXTURES = Path(__file__).parent / "fixtures" / "negative"
ALEMBIC_INI = Path(__file__).parents[1] / "alembic.ini"


@pytest.fixture
def migrated_database_url(empty_database_url: str) -> str:
    from alembic import command  # noqa: PLC0415  # only integration tests need Alembic
    from alembic.config import Config  # noqa: PLC0415

    config = Config(str(ALEMBIC_INI))
    config.attributes["database_url"] = empty_database_url
    command.upgrade(config, "head")
    return empty_database_url


@pytest.fixture
def sync_engine(migrated_database_url: str) -> Iterator[Engine]:
    engine = create_engine(migrated_database_url)
    yield engine
    engine.dispose()


@pytest.fixture
def ingestion_settings(
    make_settings: Callable[..., Settings],
    migrated_database_url: str,
    redis_url: str,
    tmp_path: Path,
) -> Settings:
    return make_settings(
        database_url=migrated_database_url, redis_url=redis_url, upload_dir=tmp_path / "uploads"
    )


@pytest.fixture
def submit_job(sync_engine: Engine, ingestion_settings: Settings) -> Callable[..., uuid.UUID]:
    """Create a pending job and its staged upload, as the API would."""
    import hashlib  # noqa: PLC0415
    import shutil  # noqa: PLC0415

    from pulse.modules.ingestion.models import IngestionJob, JobStatus  # noqa: PLC0415
    from pulse.modules.ingestion.options import IngestionOptions  # noqa: PLC0415
    from pulse.modules.ingestion.uploads import staged_path  # noqa: PLC0415

    def submit(
        source: Path, options: dict[str, Any], source_format: str | None = None
    ) -> uuid.UUID:
        job_id = uuid.uuid4()
        target = staged_path(ingestion_settings.upload_dir, job_id)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, target)
        validated = IngestionOptions.model_validate(options)
        with sync_engine.begin() as connection:
            connection.execute(
                IngestionJob.__table__.insert().values(  # type: ignore[attr-defined]
                    id=job_id,
                    status=JobStatus.PENDING,
                    dataset_name=validated.dataset_name,
                    source_filename=source.name,
                    source_format=source_format or source.suffix.lstrip("."),
                    source_sha256=hashlib.sha256(source.read_bytes()).hexdigest(),
                    source_bytes=source.stat().st_size,
                    options=validated.model_dump(mode="json"),
                    attempts=0,
                    records_processed=0,
                )
            )
        return job_id

    return submit
