import json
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

    assert loaded == {
        "pulse.modules.analytics.models",
        "pulse.modules.conformance.models",
        "pulse.modules.discovery.models",
        "pulse.modules.event_logs.models",
        "pulse.modules.ingestion.models",
        "pulse.modules.organization.models",
        "pulse.modules.variants.models",
    }
    assert {
        "dataset", "event", "ingestion_job", "ingestion_rejection", "discovery_job",
        "process_model", "process_model_activity", "process_model_transition",
        "analytics_job", "analytics_result", "analytics_transition", "analytics_activity",
        "analytics_case", "analytics_execution", "analytics_rework",
        "variant_job", "variant_grouping", "variant_activity", "variant", "variant_case",
        "reference_model", "conformance_job", "conformance_result", "conformance_activity",
        "conformance_form", "conformance_case", "conformance_deviation",
        "organization_job", "organization_result", "organization_resource", "organization_pair",
        "organization_case", "organization_handover", "sla_rule", "sla_result", "sla_case",
    } <= set(Base.metadata.tables)  # fmt: skip


# --- review regressions ---------------------------------------------------------------


@pytest.mark.parametrize(
    ("origin", "expected"),
    [("https://evil.example", 403), ("http://testserver", 422), (None, 422)],
    ids=["other-site", "same-origin", "no-origin"],
)
def test_browsers_cannot_write_cross_site(
    make_settings: Callable[..., Settings], origin: str | None, expected: int
) -> None:
    client = TestClient(create_app(make_settings()))
    headers = {"origin": origin} if origin else {}

    # An empty multipart form: same-origin and non-browser requests reach validation (422).
    response = client.post("/api/v1/ingestions/preview", files={"x": ("x", b"")}, headers=headers)

    assert response.status_code == expected
    if expected == 403:
        assert response.json()["type"] == "urn:pulse:problem:cross-origin-write"


@pytest.mark.anyio
async def test_bodies_longer_than_declared_are_cut_off() -> None:
    from pulse.http_limits import BodySizeLimitMiddleware  # noqa: PLC0415

    received: list[bytes] = []

    async def app(scope: object, receive: object, send: object) -> None:
        while True:
            message = await receive()  # type: ignore[operator]
            received.append(message.get("body", b""))
            if not message.get("more_body"):
                return

    chunks = iter([b"x" * 600, b"x" * 600])

    async def receive() -> dict[str, object]:
        body = next(chunks, b"")
        return {"type": "http.request", "body": body, "more_body": bool(body)}

    async def discard(_message: object) -> None:
        return None

    middleware = BodySizeLimitMiddleware(app, limit_for=lambda _method, _path: 1000)
    scope = {
        "type": "http",
        "method": "POST",
        "path": "/x",
        "headers": [(b"content-length", b"100")],
    }

    from pulse.http_limits import BodyTooLargeError  # noqa: PLC0415

    with pytest.raises(BodyTooLargeError):
        await middleware(scope, receive, discard)
    assert sum(len(chunk) for chunk in received) <= 1000


def test_uploads_larger_than_the_setting_are_refused_while_staging(
    make_settings: Callable[..., Settings], tmp_path: object
) -> None:
    options = {"dataset_name": "x", "mapping": {"case_id": "a", "activity": "b", "timestamp": "c"}}
    app = create_app(make_settings(max_upload_bytes=4096, upload_dir=tmp_path))

    with TestClient(app) as client:
        response = client.post(
            "/api/v1/ingestions",
            files={"file": ("big.csv", b"a,b\n" + b"1,2\n" * 2000)},  # 8 KiB: under the body limit
            data={"options": json.dumps(options)},
        )

    assert response.status_code == 413
    assert response.json()["type"] == "urn:pulse:problem:upload-too-large"


def test_a_shared_upload_directory_is_refused(tmp_path: object) -> None:
    import os  # noqa: PLC0415
    from pathlib import Path  # noqa: PLC0415

    from pulse.modules.ingestion.uploads import _private_directory  # noqa: PLC0415

    shared = Path(str(tmp_path)) / "shared"
    shared.mkdir(mode=0o777)
    os.chmod(shared, 0o777)  # noqa: S103  # deliberately unsafe, to be refused

    with pytest.raises(PermissionError):
        _private_directory(shared)


def test_cursors_with_nul_or_huge_numbers_are_bad_requests() -> None:
    from pulse.modules.event_logs.service import EventCursor  # noqa: PLC0415
    from pulse.pagination import InvalidCursorError, encode_cursor  # noqa: PLC0415

    for key in (
        ["C\x00", "2026-01-01T00:00:00+00:00", 1],
        ["C", "2026-01-01T00:00:00+00:00", 1e999],
    ):
        with pytest.raises(InvalidCursorError):
            EventCursor.decode(encode_cursor(key, scope="s"), "s")


def test_mapping_suggestions_degrade_instead_of_failing() -> None:
    from pulse.modules.event_logs.service import SourceFormat  # noqa: PLC0415
    from pulse.modules.ingestion.service import suggest_mapping  # noqa: PLC0415

    wide = ["case_id", "activity", "timestamp", *(f"c{n}" for n in range(300))]
    suggested = suggest_mapping(wide, SourceFormat.CSV)
    assert suggested is not None
    assert len(suggested.attributes) == 256
    assert (
        suggest_mapping(["case_id" + "x" * 300, "activity", "timestamp"], SourceFormat.CSV) is None
    )
