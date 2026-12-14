"""Shared fixtures.

Unit tests never open a network connection. Integration tests (``-m integration``)
need the PostgreSQL and Redis services from ``compose.yaml`` (``make services``), or
the URLs in ``PULSE_TEST_DATABASE_URL`` and ``PULSE_TEST_REDIS_URL``.
"""

import os
import uuid
from collections.abc import Callable, Iterator
from typing import Any

import pytest
from sqlalchemy import create_engine, text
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
