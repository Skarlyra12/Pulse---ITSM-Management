import json
import re
from collections.abc import Callable

import pytest
from fastapi.testclient import TestClient

from pulse.config import LogFormat, Settings
from pulse.main import create_app


def _client(make_settings: Callable[..., Settings], **overrides: object) -> TestClient:
    return TestClient(create_app(make_settings(**overrides)))


def test_a_request_id_is_generated_when_absent(make_settings: Callable[..., Settings]) -> None:
    response = _client(make_settings).get("/health/live")

    assert re.fullmatch(r"[0-9a-f]{32}", response.headers["X-Request-ID"])


def test_a_well_formed_caller_request_id_is_propagated(
    make_settings: Callable[..., Settings],
) -> None:
    response = _client(make_settings).get("/health/live", headers={"X-Request-ID": "web-7f3a.b_2"})

    assert response.headers["X-Request-ID"] == "web-7f3a.b_2"


@pytest.mark.parametrize(
    "untrusted",
    ["has spaces", "line\\nbreak", "x" * 129, "<script>", ""],
    ids=["spaces", "escaped-newline", "too-long", "markup", "empty"],
)
def test_malformed_caller_request_ids_are_replaced(
    make_settings: Callable[..., Settings], untrusted: str
) -> None:
    response = _client(make_settings).get("/health/live", headers={"X-Request-ID": untrusted})

    assert response.headers["X-Request-ID"] != untrusted
    assert re.fullmatch(r"[0-9a-f]{32}", response.headers["X-Request-ID"])


def test_json_logs_are_one_object_per_line_and_carry_the_request_id(
    make_settings: Callable[..., Settings], capsys: pytest.CaptureFixture[str]
) -> None:
    client = _client(make_settings, log_format=LogFormat.JSON)
    capsys.readouterr()  # discard output from app construction

    client.get("/no-such-page", headers={"X-Request-ID": "log-correlation-1"})

    records = [json.loads(line) for line in capsys.readouterr().out.splitlines() if line]
    access = [record for record in records if record["event"] == "http.request"]
    assert len(access) == 1
    assert access[0]["request_id"] == "log-correlation-1"
    assert access[0]["method"] == "GET"
    assert access[0]["path"] == "/no-such-page"
    assert access[0]["status"] == 404
    assert access[0]["level"] == "info"
    assert access[0]["duration_ms"] >= 0
    assert access[0]["timestamp"].endswith("Z")


@pytest.mark.parametrize(("log_level", "expected_lines"), [("INFO", 0), ("DEBUG", 1)])
def test_successful_health_probes_are_logged_at_debug(
    make_settings: Callable[..., Settings],
    capsys: pytest.CaptureFixture[str],
    log_level: str,
    expected_lines: int,
) -> None:
    client = _client(make_settings, log_format=LogFormat.JSON, log_level=log_level)
    capsys.readouterr()

    client.get("/health/live")

    records = [json.loads(line) for line in capsys.readouterr().out.splitlines() if line]
    access = [record for record in records if record["event"] == "http.request"]
    assert len(access) == expected_lines
