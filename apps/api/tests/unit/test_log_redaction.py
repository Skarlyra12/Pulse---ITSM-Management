"""What a logged exception must not carry: local variables and statement parameters (TB-39).

Every sensitive value here is the made-up ``MARKER``; no real credential is read.
"""

import json
import logging
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from typing import Any

import pytest
import structlog
from sqlalchemy import Engine, text
from sqlalchemy import create_engine as create_sqlalchemy_engine
from sqlalchemy.exc import OperationalError

from pulse.config import LogFormat, Settings
from pulse.database import create_engine, create_sync_engine
from pulse.observability import configure_logging

MARKER = "synthetic-password-not-a-secret"
_LOGGER_NAMES = ("", "uvicorn", "uvicorn.error", "uvicorn.access")


@contextmanager
def _logging_as(log_format: LogFormat) -> Iterator[None]:
    """Configure logging as the application does, then put the previous setup back.

    Used inside the test body: ``capsys`` has replaced stdout by then, and pytest's own
    capture handlers of this phase are the ones saved and restored.
    """
    loggers = [logging.getLogger(name) for name in _LOGGER_NAMES]
    saved = [(item, list(item.handlers), item.level, item.propagate) for item in loggers]
    configured = structlog.is_configured()
    config = structlog.get_config()
    configure_logging(level="INFO", log_format=log_format)
    structlog.contextvars.clear_contextvars()
    try:
        yield
    finally:
        for item, handlers, level, propagate in saved:
            item.handlers = handlers
            item.setLevel(level)
            item.propagate = propagate
        if configured:
            structlog.configure(**config)
        else:
            structlog.reset_defaults()


def _only_line(capsys: pytest.CaptureFixture[str]) -> tuple[str, dict[str, Any]]:
    lines = [line for line in capsys.readouterr().out.splitlines() if line]
    assert len(lines) == 1
    record: dict[str, Any] = json.loads(lines[0])
    return lines[0], record


def _frames(record: dict[str, Any]) -> list[dict[str, Any]]:
    return [frame for stack in record["exception"] for frame in stack["frames"]]


def _fail_holding(password: str) -> None:
    connection_parameters = {"password": password}
    raise RuntimeError(f"synthetic failure with {len(connection_parameters)} parameter")


def test_a_logged_traceback_has_its_frames_and_no_local_variables(
    capsys: pytest.CaptureFixture[str],
) -> None:
    with _logging_as(LogFormat.JSON):
        capsys.readouterr()
        try:
            _fail_holding(MARKER)
        except RuntimeError:
            structlog.get_logger("pulse.test").exception("synthetic.failed")
        line, record = _only_line(capsys)

    assert MARKER not in line
    assert record["event"] == "synthetic.failed"
    assert record["exception"][0]["exc_type"] == "RuntimeError"
    assert record["exception"][0]["exc_value"] == "synthetic failure with 1 parameter"
    frames = _frames(record)
    assert "_fail_holding" in [frame["name"] for frame in frames]
    assert all(frame["filename"] and frame["lineno"] > 0 for frame in frames)
    assert all("locals" not in frame for frame in frames)


def test_a_console_traceback_prints_no_local_variables(
    capsys: pytest.CaptureFixture[str],
) -> None:
    with _logging_as(LogFormat.CONSOLE):
        capsys.readouterr()
        try:
            _fail_holding(MARKER)
        except RuntimeError:
            structlog.get_logger("pulse.test").exception("synthetic.failed")
        output = capsys.readouterr().out

    assert MARKER not in output
    assert "_fail_holding" in output
    assert "synthetic failure with 1 parameter" in output


def test_a_failed_database_connection_does_not_log_the_password(
    make_settings: Callable[..., Settings], capsys: pytest.CaptureFixture[str]
) -> None:
    # Nothing listens on port 1: the connection is refused on this machine.
    settings = make_settings(database_url=f"postgresql://pulse:{MARKER}@127.0.0.1:1/pulse_unit")
    engine = create_sync_engine(settings)

    with _logging_as(LogFormat.JSON):
        capsys.readouterr()
        try:
            with engine.connect():
                pytest.fail("a connection to a closed port succeeded")
        except OperationalError:
            structlog.get_logger("pulse.test").exception("database.unreachable")
        line, record = _only_line(capsys)
    engine.dispose()

    assert MARKER not in line
    frames = _frames(record)
    # The driver's frames, whose locals hold the connection parameters, are in the line.
    assert any("psycopg" in frame["filename"] for frame in frames)
    assert all("locals" not in frame for frame in frames)


def _async_sync_engine(settings: Settings) -> Engine:
    return create_engine(settings).sync_engine


@pytest.mark.parametrize(
    "build", [create_sync_engine, _async_sync_engine], ids=["synchronous", "asynchronous"]
)
def test_both_engines_keep_bound_values_out_of_statement_errors(
    make_settings: Callable[..., Settings],
    capsys: pytest.CaptureFixture[str],
    build: Callable[[Settings], Engine],
) -> None:
    engine = build(make_settings())
    assert engine.hide_parameters is True

    # A statement error without a database service: in-memory SQLite, with the engine's flag.
    local = create_sqlalchemy_engine("sqlite://", hide_parameters=engine.hide_parameters)
    with _logging_as(LogFormat.JSON):
        capsys.readouterr()
        try:
            with local.connect() as connection:
                connection.execute(text("SELECT :value FROM no_such_table"), {"value": MARKER})
        except OperationalError:
            structlog.get_logger("pulse.test").exception("statement.failed")
        line, record = _only_line(capsys)
    local.dispose()

    assert MARKER not in line
    assert "SQL parameters hidden" in record["exception"][0]["exc_value"]
