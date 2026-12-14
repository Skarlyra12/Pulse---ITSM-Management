import re
from collections.abc import Callable, Iterator

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from pulse.config import Mode, Settings
from pulse.database import Base
from pulse.main import DEFAULT_BODY_LIMIT, create_app
from pulse.modules import load_all_models
from pulse.write_guard import SAFE_METHODS


def test_every_state_changing_route_is_refused_in_demo_mode(
    make_settings: Callable[..., Settings],
) -> None:
    app = create_app(make_settings(mode=Mode.DEMO, docs_enabled=False))
    client = TestClient(app)
    # Enumerate from the OpenAPI document: every documented operation, including routes
    # added in later phases.
    writes = [
        (method.upper(), re.sub(r"\{[^}]+\}", "00000000-0000-0000-0000-000000000000", path))
        for path, operations in app.openapi()["paths"].items()
        for method in operations
        if method.upper() not in SAFE_METHODS
    ]
    assert writes, "the API should have state-changing routes to protect"

    for method, path in writes:
        response = client.request(method, path, content=b"x" * 10_000)
        assert response.status_code == 403, (method, path)
        assert response.json()["type"] == "urn:pulse:problem:demo-read-only"


def test_reads_stay_available_in_demo_mode(make_settings: Callable[..., Settings]) -> None:
    client = TestClient(create_app(make_settings(mode=Mode.DEMO, docs_enabled=False)))

    assert client.get("/health/live").status_code == 200


def test_demo_mode_refuses_to_start_with_documentation_enabled(
    make_settings: Callable[..., Settings],
) -> None:
    with pytest.raises(ValidationError, match="DOCS_ENABLED must be false"):
        make_settings(mode=Mode.DEMO, docs_enabled=True)


def test_bodies_must_declare_their_length(make_settings: Callable[..., Settings]) -> None:
    client = TestClient(create_app(make_settings()))

    def chunks() -> Iterator[bytes]:
        yield b"{}"

    response = client.post("/api/v1/ingestions/preview", content=chunks())

    assert response.status_code == 411
    assert response.json()["type"] == "urn:pulse:problem:length-required"


def test_oversized_bodies_are_refused_before_reading(
    make_settings: Callable[..., Settings],
) -> None:
    client = TestClient(create_app(make_settings()))

    response = client.post("/api/v1/datasets", content=b"x" * (DEFAULT_BODY_LIMIT + 1))

    assert response.status_code == 413
    assert response.json()["type"] == "urn:pulse:problem:body-too-large"


def test_upload_limit_follows_the_setting(make_settings: Callable[..., Settings]) -> None:
    client = TestClient(create_app(make_settings(max_upload_bytes=2048)))

    response = client.post(
        "/api/v1/ingestions",
        files={"file": ("big.csv", b"a,b\n" + b"1,2\n" * 50_000)},
        data={"options": "{}"},
    )

    assert response.status_code == 413


def test_the_model_registry_finds_every_module_table() -> None:
    loaded = {module.__name__ for module in load_all_models()}

    assert loaded == {"pulse.modules.event_logs.models", "pulse.modules.ingestion.models"}
    assert {"dataset", "event", "ingestion_job", "ingestion_rejection"} <= set(Base.metadata.tables)
