"""Exports a Phase 04 result, as algorithm 1.0.0 computed and served it, for the
compatibility test of Phase 04.1 (ADR-0038).

This is not a test of the product. It runs only on the 1.0.0 code (commit f31b7d3), copied
as ``apps/api/tests/integration/test_export_1_0_0.py`` (see ``README.md``). It imports a
synthetic dataset through the real import, discovers its model, requests two analytics
results through the real API, and writes to ``dist/analytics-1.0.0/``:

- ``rows.json``: every row of every table the results need, as PostgreSQL renders it;
- ``responses.json``: the exact bodies the 1.0.0 API gave for those results.

Nothing is edited after the API gave it. The run happens in the session's own
``pulse_test_*`` database, created and dropped by the fixtures.
"""

import json
import uuid
from collections.abc import Callable
from pathlib import Path
from typing import Any

from sqlalchemy import Engine, MetaData, text
from test_analytics import (  # noqa: F401  # fixtures
    analytics_of,
    analytics_queue,
    api,
    model_of,
)
from test_discovery import import_dataset, queue  # noqa: F401  # fixtures
from test_ingestion_api import ContractClient

from pulse.modules.analytics.engine.config import ALGORITHM_VERSION

REPOSITORY = next(p for p in Path(__file__).resolve().parents if (p / "compose.yaml").exists())
EVENTS = REPOSITORY / "dist" / "tie-at-end-events.csv"  # datasets/.../tie-at-end/events.csv
OUTPUT = REPOSITORY / "dist" / "analytics-1.0.0"
NOT_EXPORTED = {"alembic_version", "ingestion_job", "ingestion_rejection"}
POLICIES = ("disambiguate", "ignore")


class Recorder:
    """Calls the API and keeps the request and the exact body of every answer."""

    def __init__(self, api: ContractClient) -> None:  # noqa: F811
        self.api = api
        self.requests: list[dict[str, Any]] = []

    def get(self, template: str, path: str, **params: Any) -> Any:
        response = self.api.call("GET", template, path, params=params)
        assert response.status_code == 200, response.text
        body = response.json()
        self.requests.append(
            {"template": template, "path": path, "params": params, "status": 200, "body": body}
        )
        return body

    def pages(self, template: str, path: str, **params: Any) -> list[Any]:
        items: list[Any] = []
        cursor = None
        while True:
            page = self.get(template, path, **params, **({"cursor": cursor} if cursor else {}))
            items.extend(page["items"])
            cursor = page["next_cursor"]
            if cursor is None:
                return items


def record_result(rec: Recorder, result_id: str) -> None:
    base = f"/api/v1/analytics/{result_id}"
    tpl = "/api/v1/analytics/{result_id}"
    rec.get(tpl, base)
    rec.get(f"{tpl}/bottlenecks", f"{base}/bottlenecks")
    rec.get(f"{tpl}/bottlenecks", f"{base}/bottlenecks", statistic="total", min_samples=1)
    rec.get(f"{tpl}/overlay", f"{base}/overlay")
    for order in ("case", "longest"):
        rec.pages(f"{tpl}/cases", f"{base}/cases", order=order)
        rec.pages(f"{tpl}/cases", f"{base}/cases", order=order, limit=3)
    for status in ("complete", "open", "missing_start", "undetermined"):
        rec.pages(f"{tpl}/cases", f"{base}/cases", status=status)
    rec.pages(f"{tpl}/cases", f"{base}/cases", rework=True)
    activities = rec.pages(f"{tpl}/activities", f"{base}/activities")
    rec.pages(f"{tpl}/activities", f"{base}/activities", limit=2)
    for activity in activities:
        for node in activity["nodes"]:
            nbase = f"{base}/activities/{node['id']}"
            ntpl = f"{tpl}/activities/{{node_id}}"
            rec.get(ntpl, nbase)
            rec.pages(f"{ntpl}/executions", f"{nbase}/executions")
            for status in ("paired", "missing_start", "missing_complete", "ambiguous"):
                rec.pages(f"{ntpl}/executions", f"{nbase}/executions", status=status)
            rec.pages(f"{ntpl}/rework", f"{nbase}/rework")
    transitions = rec.pages(f"{tpl}/transitions", f"{base}/transitions")
    rec.pages(f"{tpl}/transitions", f"{base}/transitions", limit=2)
    for transition in transitions:
        ebase = f"{base}/transitions/{transition['edge_id']}"
        etpl = f"{tpl}/transitions/{{edge_id}}"
        rec.get(etpl, ebase)
        rec.pages(f"{etpl}/pairs", f"{ebase}/pairs")
        rec.pages(f"{etpl}/pairs", f"{ebase}/pairs", limit=2)


def dump_tables(engine: Engine) -> list[dict[str, Any]]:
    """Every row of every exported table, as ``to_jsonb`` renders it, in foreign-key order."""
    metadata = MetaData()
    metadata.reflect(engine)
    exported: list[dict[str, Any]] = []
    with engine.connect() as connection:
        connection.execute(text("SET TIME ZONE 'UTC'"))
        for table in metadata.sorted_tables:
            if table.name in NOT_EXPORTED:
                continue
            order = ", ".join(f'"{column.name}"' for column in table.primary_key.columns)
            rendered = connection.execute(
                text(f'SELECT to_jsonb(t)::text FROM "{table.name}" t ORDER BY {order}')  # noqa: S608
            ).scalars()
            rows = []
            for original in rendered:
                row = json.loads(original)
                # The JSON file must give PostgreSQL back exactly this row.
                again = connection.execute(
                    text("SELECT CAST(:row AS jsonb)::text"), {"row": json.dumps(row)}
                ).scalar_one()
                assert again == original, (table.name, original, again)
                rows.append(row)
            exported.append({"table": table.name, "rows": rows})
    return exported


def write(name: str, document: Any) -> None:
    OUTPUT.mkdir(parents=True, exist_ok=True)
    (OUTPUT / name).write_text(
        json.dumps(document, indent=1, sort_keys=True, ensure_ascii=False) + "\n"
    )


def test_export_a_result_as_1_0_0_computed_it(
    api: ContractClient,  # noqa: F811
    import_dataset: Callable[..., uuid.UUID],  # noqa: F811
    sync_engine: Engine,
) -> None:
    assert ALGORITHM_VERSION == "1.0.0"  # before anything is written
    mapping = {key: key for key in ("case_id", "activity", "timestamp", "lifecycle", "resource")}
    dataset = import_dataset(EVENTS, "tie-at-end", mapping)
    model = model_of(api, dataset, "activity_lifecycle")
    rec = Recorder(api)
    results = []
    for policy in POLICIES:
        job = analytics_of(api, model, end_activities=["Close"], resources=policy)
        assert job["algorithm_version"] == "1.0.0"
        rec.get("/api/v1/analytics-jobs/{job_id}", f"/api/v1/analytics-jobs/{job['id']}")
        record_result(rec, job["result_id"])
        results.append({"policy": policy, "job_id": job["id"], "result_id": job["result_id"]})
    rec.get("/api/v1/models/{model_id}/analytics", f"/api/v1/models/{model}/analytics")
    for item in rec.requests[-1]["body"]:
        assert item["algorithm_version"] == "1.0.0"

    write(
        "rows.json",
        {
            "algorithm_version": ALGORITHM_VERSION,
            "dataset_id": str(dataset),
            "model_id": model,
            "results": results,
            "tables": dump_tables(sync_engine),
        },
    )
    write("responses.json", {"algorithm_version": ALGORITHM_VERSION, "requests": rec.requests})
