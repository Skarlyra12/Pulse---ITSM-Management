"""The ingestion and dataset API end to end, with every response checked against the
published OpenAPI contract (contract tests)."""

import json
import uuid
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from httpx2 import Response
from jsonschema import Draft202012Validator

from pulse.config import Settings
from pulse.database import create_sync_engine
from pulse.main import create_app
from pulse.modules.ingestion.api import get_job_queue
from pulse.modules.ingestion.pipeline import IngestionPipeline

pytestmark = pytest.mark.integration

DATASETS = Path(__file__).resolve().parents[4] / "datasets" / "synthetic"
NEGATIVE = Path(__file__).resolve().parents[1] / "fixtures" / "negative"
TINY_CSV = DATASETS / "itsm-tiny" / "events.csv"
MAPPING = {
    "case_id": "case_id",
    "activity": "activity",
    "timestamp": "timestamp",
    "resource": "resource",
    "lifecycle": "lifecycle",
    "attributes": ["priority", "category"],
}


class InlineQueue:
    """Runs the job immediately, in-process, as a worker would."""

    def __init__(self, settings: Settings) -> None:
        self.engine = create_sync_engine(settings)
        self.settings = settings

    def enqueue(self, job_id: uuid.UUID) -> None:
        IngestionPipeline(self.engine, self.settings).run(job_id)


class BrokenQueue:
    def enqueue(self, job_id: uuid.UUID) -> None:
        raise ConnectionError("broker down")


class ContractClient:
    """A test client that validates every response against the OpenAPI document."""

    def __init__(self, client: TestClient) -> None:
        self.client = client
        self.document = client.app.openapi()  # type: ignore[attr-defined]

    def call(self, method: str, template: str, path: str | None = None, **kwargs: Any) -> Response:
        response = self.client.request(method, path or template, **kwargs)
        operation = self.document["paths"][template][method.lower()]["responses"]
        status = str(response.status_code)
        documented = operation.get(status) or operation.get(f"{status[0]}XX")
        assert documented, f"{method} {template} returned undocumented status {status}"
        content = documented.get("content")
        if content:
            media_type = response.headers["content-type"].split(";")[0]
            assert media_type in content, f"{media_type} not documented for {status}"
            schema = {**content[media_type]["schema"], "components": self.document["components"]}
            Draft202012Validator(schema).validate(response.json())
        return response


@pytest.fixture
def inline_queue(ingestion_settings: Settings) -> Iterator[InlineQueue]:
    queue = InlineQueue(ingestion_settings)
    yield queue
    queue.engine.dispose()


@pytest.fixture
def api(ingestion_settings: Settings, inline_queue: InlineQueue) -> Iterator[ContractClient]:
    app = create_app(ingestion_settings)
    app.dependency_overrides[get_job_queue] = lambda: inline_queue
    with TestClient(app) as client:
        yield ContractClient(client)


def _upload(api: ContractClient, path: Path, **options: Any) -> Response:
    body = {"dataset_name": "incidents", "mapping": MAPPING, **options}
    return api.call(
        "POST",
        "/api/v1/ingestions",
        files={"file": (path.name, path.read_bytes())},
        data={"options": json.dumps(body)},
    )


def test_preview_shows_structure_and_suggests_a_mapping(api: ContractClient) -> None:
    response = api.call(
        "POST",
        "/api/v1/ingestions/preview",
        files={"file": ("events.csv", TINY_CSV.read_bytes()[:700])},
        data={"options": json.dumps({"partial": True})},
    )

    assert response.status_code == 200
    preview = response.json()
    assert preview["format"] == "csv"
    assert preview["fields"][:3] == ["case_id", "activity", "timestamp"]
    assert preview["records"][0]["activity"] == "Register incident"
    assert preview["suggested_mapping"] == MAPPING


def test_import_explore_and_delete_a_dataset(api: ContractClient) -> None:
    created = _upload(api, TINY_CSV)
    assert created.status_code == 202
    job_id = created.json()["id"]
    assert created.headers["location"] == f"/api/v1/ingestions/{job_id}"

    job = api.call("GET", "/api/v1/ingestions/{job_id}", f"/api/v1/ingestions/{job_id}").json()
    assert job["status"] == "completed"
    assert job["records_processed"] == 24
    dataset_id = job["dataset_id"]

    jobs = api.call("GET", "/api/v1/ingestions").json()
    assert [j["id"] for j in jobs] == [job_id]

    report = api.call(
        "GET", "/api/v1/ingestions/{job_id}/report", f"/api/v1/ingestions/{job_id}/report"
    ).json()
    assert report["events_accepted"] == 24

    (listed,) = api.call("GET", "/api/v1/datasets").json()
    assert (listed["id"], listed["version"], listed["event_count"]) == (dataset_id, 1, 24)
    detail = api.call(
        "GET", "/api/v1/datasets/{dataset_id}", f"/api/v1/datasets/{dataset_id}"
    ).json()
    assert detail["ingestion_settings"]["mapping"] == MAPPING
    assert detail["source"]["sha256"] == job["source"]["sha256"]

    events: list[dict[str, Any]] = []
    cursor = None
    while True:
        params = {"limit": 5, **({"cursor": cursor} if cursor else {})}
        page = api.call(
            "GET",
            "/api/v1/datasets/{dataset_id}/events",
            f"/api/v1/datasets/{dataset_id}/events",
            params=params,
        ).json()
        events.extend(page["items"])
        cursor = page["next_cursor"]
        if cursor is None:
            break
    assert len(events) == 24
    keys = [(e["case_id"], e["timestamp"], e["source_sequence"]) for e in events]
    assert keys == sorted(keys)  # canonical trace order
    inc4 = [e["activity"] for e in events if e["case_id"] == "INC-4"]
    assert inc4[:3] == ["Register incident", "Categorise", "Assign to group"]  # time, not source

    only_inc2 = api.call(
        "GET",
        "/api/v1/datasets/{dataset_id}/events",
        f"/api/v1/datasets/{dataset_id}/events",
        params={"case_id": "INC-2"},
    ).json()
    assert len(only_inc2["items"]) == 7

    deleted = api.call("DELETE", "/api/v1/datasets/{dataset_id}", f"/api/v1/datasets/{dataset_id}")
    assert deleted.status_code == 204
    gone = api.call("GET", "/api/v1/datasets/{dataset_id}", f"/api/v1/datasets/{dataset_id}")
    assert gone.status_code == 404
    assert gone.json()["type"] == "urn:pulse:problem:dataset-not-found"


def test_rejections_are_paginated_and_traceable(api: ContractClient) -> None:
    mapping = {k: v for k, v in MAPPING.items() if k != "attributes"}
    job_id = _upload(api, NEGATIVE / "malformed.csv", mapping=mapping, policy="permissive").json()[
        "id"
    ]
    template = "/api/v1/ingestions/{job_id}/rejections"

    first = api.call(
        "GET", template, f"/api/v1/ingestions/{job_id}/rejections", params={"limit": 3}
    ).json()
    rest = api.call(
        "GET",
        template,
        f"/api/v1/ingestions/{job_id}/rejections",
        params={"limit": 3, "cursor": first["next_cursor"]},
    ).json()

    sequences = [r["source_sequence"] for r in first["items"] + rest["items"]]
    assert sequences == [2, 3, 4, 5, 6]
    assert rest["next_cursor"] is None


@pytest.mark.parametrize(
    ("path", "options", "fragment"),
    [
        (TINY_CSV, {"format": "xes"}, "format_mismatch"),
        (TINY_CSV, {"mapping": {**MAPPING, "case_id": "number"}}, "missing_mapped_field"),
        (NEGATIVE / "xxe.xes", {"format": "csv"}, "format_mismatch"),
    ],
)
def test_unusable_sources_are_refused_at_upload(
    api: ContractClient, path: Path, options: dict[str, Any], fragment: str
) -> None:
    response = _upload(api, path, **options)

    assert response.status_code == 422
    assert response.json()["type"] == "urn:pulse:problem:invalid-source"
    assert fragment in response.json()["detail"]


def test_binary_uploads_are_refused_by_content(api: ContractClient, tmp_path: Path) -> None:
    disguised = tmp_path / "events.csv"
    disguised.write_bytes(b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR" + bytes(range(256)))

    response = _upload(api, disguised)

    assert response.status_code == 422
    assert "unsupported_content" in response.json()["detail"]


def test_invalid_options_are_explained_without_echoing_them(api: ContractClient) -> None:
    response = api.call(
        "POST",
        "/api/v1/ingestions",
        files={"file": ("e.csv", TINY_CSV.read_bytes())},
        data={"options": json.dumps({"dataset_name": "secret-name-xyz", "mapping": {}})},
    )

    assert response.status_code == 422
    assert response.json()["type"] == "urn:pulse:problem:invalid-ingestion-options"
    assert "mapping.case_id" in response.json()["detail"]
    assert "secret-name-xyz" not in response.text


def test_a_broker_outage_leaves_the_job_pending_for_the_reconciler(
    ingestion_settings: Settings,
) -> None:
    app = create_app(ingestion_settings)
    app.dependency_overrides[get_job_queue] = BrokenQueue
    with TestClient(app) as raw:
        api = ContractClient(raw)
        response = _upload(api, TINY_CSV)
        assert response.status_code == 202
        (job,) = api.call("GET", "/api/v1/ingestions").json()
    assert (job["status"], job["error"]) == ("pending", None)
    # The staged file stays: the reconciler hands the job over once the broker is back
    # (covered in test_reliability.py).
    assert any(Path(ingestion_settings.upload_dir).glob("*.upload"))


def test_unknown_resources_and_bad_cursors_are_problems(api: ContractClient) -> None:
    missing = uuid.uuid4()
    job = api.call("GET", "/api/v1/ingestions/{job_id}", f"/api/v1/ingestions/{missing}")
    events = api.call(
        "GET",
        "/api/v1/datasets/{dataset_id}/events",
        f"/api/v1/datasets/{missing}/events",
        params={"cursor": "not-a-cursor"},
    )

    assert job.status_code == 404
    assert events.status_code in {400, 404}
