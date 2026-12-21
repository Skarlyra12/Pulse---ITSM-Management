"""Process analytics against real PostgreSQL: requests, results, provenance, identity,
concurrency, fencing, deletion and limits (ADR-0028 to ADR-0032)."""

import asyncio
import json
import threading
import uuid
from collections import Counter
from collections.abc import Callable, Iterator
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, func, select, text, update
from sqlalchemy.exc import DBAPIError, OperationalError
from sqlalchemy.orm import Session
from test_discovery import (  # noqa: F401  # fixtures and helpers shared with discovery
    FIXTURES,
    MAPPING,
    SYNTHETIC,
    InlineDiscoveryQueue,
    RecordingQueue,
    assert_not_echoed,
    import_dataset,
    queue,
)
from test_ingestion_api import ContractClient

from pulse.config import Settings
from pulse.database import create_engine as create_async_engine
from pulse.database import create_sessionmaker, create_sync_engine
from pulse.leasing import Outcome
from pulse.main import create_app
from pulse.modules.analytics import pipeline as analytics_pipeline
from pulse.modules.analytics import service, tasks
from pulse.modules.analytics.api import get_analytics_queue
from pulse.modules.analytics.engine import (
    AnalyticsConfig,
    CompletionPolicy,
    LifecyclePolicy,
    ResourcePolicy,
    analyse_ordered,
    reference,
)
from pulse.modules.analytics.engine.bottlenecks import Candidate, rank
from pulse.modules.analytics.jobs import JOBS, claim
from pulse.modules.analytics.models import (
    AnalyticsJob,
    AnalyticsResult,
    AnalyticsStatus,
    CaseRow,
    ExecutionRow,
    ReworkRow,
)
from pulse.modules.analytics.pipeline import AnalyticsPipeline
from pulse.modules.discovery.api import get_discovery_queue
from pulse.modules.event_logs.models import Event
from pulse.modules.event_logs.service import read_analysis_events
from pulse.pagination import cursor_scope, encode_cursor

pytestmark = pytest.mark.integration

REPOSITORY = Path(__file__).resolve().parents[4]
ANALYTICS_FIXTURES = REPOSITORY / "datasets" / "synthetic" / "analytics-fixtures"


class InlineAnalyticsQueue:
    """Runs the analytics job immediately, in-process, as a worker would."""

    def __init__(self, settings: Settings) -> None:
        self.engine = create_sync_engine(settings)
        self.settings = settings
        self.sent: list[uuid.UUID] = []

    def enqueue(self, job_id: uuid.UUID) -> None:
        self.sent.append(job_id)
        AnalyticsPipeline(self.engine, self.settings).run(job_id)


@pytest.fixture
def analytics_queue(ingestion_settings: Settings) -> Iterator[InlineAnalyticsQueue]:
    inline = InlineAnalyticsQueue(ingestion_settings)
    yield inline
    inline.engine.dispose()


@pytest.fixture
def api(
    ingestion_settings: Settings,
    queue: InlineDiscoveryQueue,  # noqa: F811
    analytics_queue: InlineAnalyticsQueue,
) -> Iterator[ContractClient]:
    app = create_app(ingestion_settings)
    app.dependency_overrides[get_discovery_queue] = lambda: queue
    app.dependency_overrides[get_analytics_queue] = lambda: analytics_queue
    with TestClient(app) as client:
        yield ContractClient(client)


def model_of(
    api: ContractClient, dataset_id: uuid.UUID, projection: str = "activity_lifecycle"
) -> str:
    job = api.call(
        "POST",
        "/api/v1/datasets/{dataset_id}/discoveries",
        f"/api/v1/datasets/{dataset_id}/discoveries",
        json={"projection": projection},
    ).json()
    assert job["model_id"], job
    return str(job["model_id"])


def analytics_of(api: ContractClient, model_id: str, **body: Any) -> dict[str, Any]:
    response = api.call(
        "POST",
        "/api/v1/models/{model_id}/analytics",
        f"/api/v1/models/{model_id}/analytics",
        json=body,
    )
    assert response.status_code in (200, 202), response.text
    job: dict[str, Any] = response.json()
    assert job["status"] == "completed", job
    return job


def get(api: ContractClient, template: str, path: str, **params: Any) -> Any:
    response = api.call("GET", template, path, params=params)
    assert response.status_code == 200, response.text
    return response.json()


LIFECYCLE_MAPPING = {**MAPPING, "resource": "resource"}


def _import_fixture(import_dataset: Callable[..., uuid.UUID], name: str) -> uuid.UUID:  # noqa: F811
    path = ANALYTICS_FIXTURES / name / "events.csv"
    header = path.read_text().splitlines()[0].split(",")
    mapping = {
        key: key
        for key in ("case_id", "activity", "timestamp", "lifecycle", "resource")
        if key in header
    }
    return import_dataset(path, name, mapping)


def _pages(api: ContractClient, template: str, path: str, **params: Any) -> list[Any]:
    """Every item of a paginated list, following its cursors."""
    items: list[Any] = []
    cursor = None
    while True:
        page = get(api, template, path, **params, **({"cursor": cursor} if cursor else {}))
        items.extend(page["items"])
        cursor = page["next_cursor"]
        if cursor is None:
            return items


def _distribution(view: dict[str, Any] | None) -> dict[str, Any] | None:
    """An API distribution in the reference implementation's form."""
    if view is None:
        return None
    return {
        "count": view["count"],
        "zero": view["zero"],
        "min": view["min_us"],
        "max": view["max_us"],
        "median": view["median_us"],
        "mean": view["mean_us"],
        "p90": view["p90_us"],
        "p95": view["p95_us"],
        "total": int(view["total_us"]),
        "histogram": view["histogram"],
    }


# --- requests, results and the contract ----------------------------------------------------


def test_a_result_is_computed_stored_and_served(
    api: ContractClient,
    import_dataset: Callable[..., uuid.UUID],  # noqa: F811
    analytics_queue: InlineAnalyticsQueue,
) -> None:
    dataset = import_dataset(FIXTURES / "lifecycle" / "events.csv", "lifecycle")
    model = model_of(api, dataset)
    first = api.call(
        "POST",
        "/api/v1/models/{model_id}/analytics",
        f"/api/v1/models/{model}/analytics",
        json={"end_activities": ["Ship goods"]},
    )
    assert first.status_code == 202
    job = first.json()
    assert first.headers["location"] == f"/api/v1/analytics-jobs/{job['id']}"
    assert job["status"] == "completed"
    assert job["config"]["completion"] == {"end_activities": ["Ship goods"], "start_activities": []}
    assert job["config"]["statistics"]["quantiles"] == "hyndman-fan-7"
    assert set(job["timings"]) >= {
        "retrieval_ms",
        "ordering_ms",
        "computation_ms",
        "aggregation_ms",
        "serialization_ms",
        "persistence_ms",
    }

    # The same request again: the stored result, not a second computation.
    again = api.call(
        "POST",
        "/api/v1/models/{model_id}/analytics",
        f"/api/v1/models/{model}/analytics",
        json={"end_activities": ["Ship goods"], "resources": "disambiguate"},
    )
    assert again.status_code == 200
    assert again.json()["id"] == job["id"]
    assert len(analytics_queue.sent) == 1

    result_id = job["result_id"]
    listed = get(api, "/api/v1/models/{model_id}/analytics", f"/api/v1/models/{model}/analytics")
    assert [r["id"] for r in listed] == [result_id]
    result = get(api, "/api/v1/analytics/{result_id}", f"/api/v1/analytics/{result_id}")
    assert result["model_id"] == model
    assert result["unit"] == "microseconds"
    assert result["histogram_edges_us"][:3] == [0, 1_000_000, 60_000_000]
    assert result["summary"]["completeness"] == {
        "complete": 2,
        "open": 0,
        "missing_start": 0,
        "undetermined": 0,
    }
    assert result["case_throughput"]["distribution"]["median_us"] == 12_600_000_000
    # Sums can exceed 2^53: they travel as decimal strings.
    assert result["case_throughput"]["distribution"]["total_us"] == "25200000000"
    assert (
        get(api, "/api/v1/analytics-jobs/{job_id}", f"/api/v1/analytics-jobs/{job['id']}")[
            "result_id"
        ]
        == result_id
    )


def test_stored_results_reproduce_the_hand_calculated_fixtures(
    api: ContractClient,
    import_dataset: Callable[..., uuid.UUID],  # noqa: F811
) -> None:
    # The tie fixtures: ADR-0038's last-instant tie, through the real pipeline (TB-02)
    ties = ("tie-at-end", "tie-order")
    for name in ("completeness", "lifecycle-gaps", "outliers-and-precision", *ties):
        expected = json.loads((ANALYTICS_FIXTURES / name / "expected.json").read_text())
        model = model_of(api, _import_fixture(import_dataset, name), expected["projection"])
        for run in expected["runs"]:
            job = analytics_of(api, model, **run["config"])
            path = f"/api/v1/analytics/{job['result_id']}"
            result = get(api, "/api/v1/analytics/{result_id}", path)
            if name in ties:
                # each case's status and reason, as the hand calculation states them
                served = {
                    c["case_id"]: c
                    for c in _pages(api, "/api/v1/analytics/{result_id}/cases", f"{path}/cases")
                }
                assert set(served) == set(run["cases"]), (name, run["config"])
                for case_id, stated in run["cases"].items():
                    assert served[case_id]["status"] == stated["status"], (run["config"], case_id)
                    assert served[case_id]["status_reason"] == stated["status_reason"], (
                        run["config"],
                        case_id,
                    )
                    if "span" in stated:
                        assert served[case_id]["span_us"] == stated["span"], (
                            run["config"],
                            case_id,
                        )
                    assert served[case_id]["contributes_to_throughput"] == (
                        stated["status"] == "complete" and served[case_id]["events"] >= 2
                    )
            for key in ("case_throughput", "observed_span"):
                if key in run:
                    stored = dict(
                        result[key], distribution=_distribution(result[key]["distribution"])
                    )
                    assert stored == run[key], (name, key)
            if "summary" in run:
                for key, value in run["summary"].items():
                    assert result["summary"][key] == value, (name, key)
            activities = {
                a["activity"]: a
                for a in _pages(
                    api, "/api/v1/analytics/{result_id}/activities", f"{path}/activities"
                )
            }
            for activity, stated in run.get("activities", {}).items():
                for key in ("processing", "waiting"):
                    if key in stated:
                        stored = activities[activity][key]
                        stored = dict(stored, distribution=_distribution(stored["distribution"]))
                        assert stored == stated[key], (name, activity, key)


def test_requests_are_validated_before_any_job_exists(
    api: ContractClient,
    import_dataset: Callable[..., uuid.UUID],  # noqa: F811
    sync_engine: Engine,
    capsys: pytest.CaptureFixture[str],
    caplog: pytest.LogCaptureFixture,
) -> None:
    model = model_of(api, import_dataset(FIXTURES / "lifecycle" / "events.csv", "lifecycle"))
    path = f"/api/v1/models/{model}/analytics"
    capsys.readouterr()
    submitted = ["Teleport", "Téléporter ✈ 転送", "Quote \" and ' marks", "L" * 4096]
    unknown = api.call(
        "POST",
        "/api/v1/models/{model_id}/analytics",
        path,
        json={"end_activities": ["Ship goods", *submitted[:2]], "start_activities": submitted[2:]},
    )
    assert unknown.status_code == 422
    problem = unknown.json()
    assert problem["type"] == "urn:pulse:problem:unknown-activity"
    assert problem["detail"] == "4 declared activities are not activities of this model."
    assert problem["unknown_activity_count"] == 4
    assert "unknown_activities" not in problem
    # No submitted string, in either encoding, anywhere in the body or the logs.
    output = capsys.readouterr()
    raw = unknown.content.decode()
    for name in submitted:
        escaped = json.dumps(name)[1:-1]
        for surface in (raw, output.out, output.err, caplog.text):
            assert name not in surface
            assert escaped not in surface
    for body in (
        {"start_activities": ["Approve order"]},  # a start needs an end
        {"end_activities": [""]},
        {"resources": "guess"},
        {"end_activities": ["Ship goods"], "extra": 1},
    ):
        assert (
            api.call("POST", "/api/v1/models/{model_id}/analytics", path, json=body).status_code
            == 422
        )
    missing = api.call(
        "POST",
        "/api/v1/models/{model_id}/analytics",
        f"/api/v1/models/{uuid.uuid4()}/analytics",
        json={},
    )
    assert missing.status_code == 404
    with Session(sync_engine) as session:
        assert session.scalar(select(func.count()).select_from(AnalyticsJob)) == 0
    for template, value in (
        ("/api/v1/analytics/{result_id}", f"/api/v1/analytics/{uuid.uuid4()}"),
        ("/api/v1/analytics-jobs/{job_id}", f"/api/v1/analytics-jobs/{uuid.uuid4()}"),
    ):
        assert api.call("GET", template, value).status_code == 404


# --- provenance reconciles with every aggregate (ADR-0032) --------------------------------


def test_every_aggregate_reconciles_with_its_observations(
    api: ContractClient,
    import_dataset: Callable[..., uuid.UUID],  # noqa: F811
) -> None:
    """o2c-small: lifecycle pairs (Pick goods), rework (reminders), open and complete cases."""
    dataset = import_dataset(SYNTHETIC / "o2c-small" / "events.csv", "o2c", LIFECYCLE_MAPPING)
    model = model_of(api, dataset)
    job = analytics_of(api, model, end_activities=["Receive payment"])
    path = f"/api/v1/analytics/{job['result_id']}"
    result = get(api, "/api/v1/analytics/{result_id}", path)

    # Cases: statuses, spans and throughput, from the per-case rows alone.
    cases = _pages(api, "/api/v1/analytics/{result_id}/cases", f"{path}/cases", limit=37)
    assert len(cases) == result["summary"]["cases"]
    assert Counter(c["status"] for c in cases) == {
        k: v for k, v in result["summary"]["completeness"].items() if v
    }
    throughput = [c["span_us"] for c in cases if c["contributes_to_throughput"]]
    assert reference.distribution(throughput) == _distribution(
        result["case_throughput"]["distribution"]
    )
    spans = [c["span_us"] for c in cases if c["events"] > 1]
    assert reference.distribution(spans) == _distribution(result["observed_span"]["distribution"])
    longest = _pages(
        api, "/api/v1/analytics/{result_id}/cases", f"{path}/cases", order="longest", limit=23
    )
    assert [c["span_us"] for c in longest] == sorted((c["span_us"] for c in cases), reverse=True)
    complete = _pages(
        api, "/api/v1/analytics/{result_id}/cases", f"{path}/cases", status="complete"
    )
    assert len(complete) == result["summary"]["completeness"]["complete"]

    # Transitions: the pairs behind each elapsed-time distribution.
    transitions = _pages(
        api, "/api/v1/analytics/{result_id}/transitions", f"{path}/transitions", limit=5
    )
    assert sum(t["elapsed"]["count"] for t in transitions) == result["summary"]["adjacent_pairs"]
    for transition in transitions:
        pairs = _pages(
            api,
            "/api/v1/analytics/{result_id}/transitions/{edge_id}/pairs",
            f"{path}/transitions/{transition['edge_id']}/pairs",
            limit=50,
        )
        assert reference.distribution([p["elapsed_us"] for p in pairs]) == _distribution(
            transition["elapsed"]
        )
        for pair in pairs[:3]:
            assert pair["source"]["activity"] == transition["source"]["activity"]
            assert pair["target"]["activity"] == transition["target"]["activity"]

    # Executions and rework, per activity node.
    nodes = {
        (t["source"]["activity"], t["source"]["lifecycle"]): t["source"]["id"] for t in transitions
    }
    pick = nodes[("Pick goods", "start")]
    metric = get(
        api, "/api/v1/analytics/{result_id}/activities/{node_id}", f"{path}/activities/{pick}"
    )
    assert metric["node"]["id"] == pick
    rows = _pages(
        api,
        "/api/v1/analytics/{result_id}/activities/{node_id}/executions",
        f"{path}/activities/{pick}/executions",
        limit=40,
    )
    processing = metric["processing"]
    assert len(rows) == processing["considered"]
    statuses = Counter(r["status"] for r in rows)
    assert statuses["paired"] == processing["eligible"]
    assert {k: statuses.get(k, 0) for k in processing["excluded"]} == processing["excluded"]
    assert reference.distribution(
        [r["duration_us"] for r in rows if r["status"] == "paired"]
    ) == _distribution(processing["distribution"])
    waited = [r["waiting_us"] for r in rows if r["waiting_us"] is not None]
    assert reference.distribution(waited) == _distribution(metric["waiting"]["distribution"])
    for row in rows[:5]:
        assert row["duration_us"] == _us(row["complete"]["timestamp"]) - _us(
            row["start"]["timestamp"]
        )

    reminders = (
        nodes.get(("Send payment reminder", None)) or nodes[("Send payment reminder", "complete")]
    )
    reminder = get(
        api, "/api/v1/analytics/{result_id}/activities/{node_id}", f"{path}/activities/{reminders}"
    )
    repeated = _pages(
        api,
        "/api/v1/analytics/{result_id}/activities/{node_id}/rework",
        f"{path}/activities/{reminders}/rework",
        limit=7,
    )
    assert len(repeated) == reminder["rework_cases"] > 0
    assert sum(r["executions"] - 1 for r in repeated) == reminder["extra_executions"]
    reworked = _pages(api, "/api/v1/analytics/{result_id}/cases", f"{path}/cases", rework="true")
    assert len(reworked) == result["summary"]["rework"]["cases_with_rework"]
    assert (
        sum(c["rework_executions"] for c in reworked)
        == result["summary"]["rework"]["extra_executions"]
    )


def _us(timestamp: str) -> int:
    from datetime import datetime  # noqa: PLC0415

    moment = datetime.fromisoformat(timestamp)
    return int(moment.timestamp()) * 1_000_000 + moment.microsecond


def test_bottleneck_rankings_follow_the_stated_rule(
    api: ContractClient,
    import_dataset: Callable[..., uuid.UUID],  # noqa: F811
) -> None:
    dataset = import_dataset(SYNTHETIC / "itsm-small" / "events.csv", "itsm", LIFECYCLE_MAPPING)
    model = model_of(api, dataset, "activity")
    job = analytics_of(api, model, end_activities=["Close"])
    path = f"/api/v1/analytics/{job['result_id']}"
    transitions = _pages(api, "/api/v1/analytics/{result_id}/transitions", f"{path}/transitions")
    for statistic in ("median", "p90", "p95", "mean", "total"):
        for min_samples in (1, 5, 20):
            page = get(
                api,
                "/api/v1/analytics/{result_id}/bottlenecks",
                f"{path}/bottlenecks",
                statistic=statistic,
                min_samples=min_samples,
                limit=500,
            )
            key = {
                "median": "median_us",
                "p90": "p90_us",
                "p95": "p95_us",
                "mean": "mean_us",
                "total": "total_us",
            }[statistic]
            expected = rank(
                [
                    Candidate(
                        uuid.UUID(t["edge_id"]),
                        t["position"],
                        t["elapsed"]["count"],
                        int(t["elapsed"][key]),
                    )
                    for t in transitions
                ],
                statistic,
                min_samples,
            )
            assert [
                (i["rank"], i["tied"], i["transition"]["edge_id"], int(i["value_us"]))
                for i in page["items"]
            ] == [
                (r.rank, r.tied, str(r.candidate.edge_id), r.candidate.value)
                for r in expected.ranked
            ]
            assert page["below_min_samples"] == expected.below_min_samples
            assert page["considered"] == len(transitions)
            assert "Not a cause" in page["interpretation"]
    top = get(api, "/api/v1/analytics/{result_id}/bottlenecks", f"{path}/bottlenecks", limit=3)
    assert len(top["items"]) == 3
    assert (top["statistic"], top["min_samples"]) == ("median", 5)


def test_an_overlay_covers_exactly_its_views_elements(
    api: ContractClient,
    import_dataset: Callable[..., uuid.UUID],  # noqa: F811
    ingestion_settings: Settings,
    queue: InlineDiscoveryQueue,  # noqa: F811
    analytics_queue: InlineAnalyticsQueue,
) -> None:
    dataset = import_dataset(SYNTHETIC / "itsm-small" / "events.csv", "itsm", LIFECYCLE_MAPPING)
    model = model_of(api, dataset, "activity")
    job = analytics_of(api, model, end_activities=["Close"])
    path = f"/api/v1/analytics/{job['result_id']}"
    for thresholds in ({}, {"min_transition_occurrences": 6}, {"min_activity_occurrences": 30}):
        view = get(
            api, "/api/v1/models/{model_id}/graph", f"/api/v1/models/{model}/graph", **thresholds
        )
        overlay = get(api, "/api/v1/analytics/{result_id}/overlay", f"{path}/overlay", **thresholds)
        assert overlay["view_id"] == view["view_id"]
        assert [a["node"]["id"] for a in overlay["activities"]] == [
            a["id"] for a in view["activities"]
        ]
        assert [t["edge_id"] for t in overlay["transitions"]] == [
            t["id"] for t in view["transitions"]
        ]
        for transition, drawn in zip(overlay["transitions"], view["transitions"], strict=True):
            assert transition["elapsed"]["count"] == drawn["occurrences"]
    assert (
        api.call(
            "GET",
            "/api/v1/analytics/{result_id}/overlay",
            f"{path}/overlay",
            params={"min_activity_occurrences": "05"},
        ).status_code
        == 422
    )

    small = ingestion_settings.model_copy(update={"graph_view_max_activities": 2})
    app = create_app(small)
    app.dependency_overrides[get_discovery_queue] = lambda: queue
    app.dependency_overrides[get_analytics_queue] = lambda: analytics_queue
    with TestClient(app) as client:
        refused = ContractClient(client).call(
            "GET", "/api/v1/analytics/{result_id}/overlay", f"{path}/overlay"
        )
    assert refused.status_code == 422
    assert refused.json()["type"] == "urn:pulse:problem:graph-view-too-large"


def test_cursors_belong_to_their_own_list(
    api: ContractClient,
    import_dataset: Callable[..., uuid.UUID],  # noqa: F811
) -> None:
    dataset = import_dataset(SYNTHETIC / "itsm-small" / "events.csv", "itsm", LIFECYCLE_MAPPING)
    job = analytics_of(api, model_of(api, dataset, "activity"), end_activities=["Close"])
    path = f"/api/v1/analytics/{job['result_id']}"
    cursor = get(api, "/api/v1/analytics/{result_id}/cases", f"{path}/cases", limit=1)[
        "next_cursor"
    ]
    assert cursor
    for params in ({"order": "longest"}, {"status": "open"}, {"rework": "true"}):
        refused = api.call(
            "GET",
            "/api/v1/analytics/{result_id}/cases",
            f"{path}/cases",
            params={**params, "cursor": cursor},
        )
        assert refused.status_code == 400
        assert refused.json()["type"] == "urn:pulse:problem:cursor-mismatch"
    other = api.call(
        "GET",
        "/api/v1/analytics/{result_id}/transitions",
        f"{path}/transitions",
        params={"cursor": cursor},
    )
    assert other.json()["type"] == "urn:pulse:problem:cursor-mismatch"
    assert (
        api.call(
            "GET", "/api/v1/analytics/{result_id}/cases", f"{path}/cases", params={"cursor": "nope"}
        ).status_code
        == 400
    )


@pytest.mark.parametrize("value", [2**31, 2**63, 2**64])
def test_a_forged_integer_cursor_is_refused_not_a_server_error(
    api: ContractClient,
    import_dataset: Callable[..., uuid.UUID],  # noqa: F811
    value: int,
) -> None:
    dataset = import_dataset(SYNTHETIC / "itsm-small" / "events.csv", "itsm", LIFECYCLE_MAPPING)
    job = analytics_of(api, model_of(api, dataset, "activity"), end_activities=["Close"])
    result_id = job["result_id"]
    path = f"/api/v1/analytics/{result_id}"
    activities = get(api, "/api/v1/analytics/{result_id}/activities", f"{path}/activities")
    node_id = uuid.UUID(activities["items"][0]["nodes"][0]["id"])
    base = "/api/v1/analytics/{result_id}"
    # (template, path, parameters, scope, key): Integer positions stop at 2**31 - 1
    lists: list[tuple[str, str, dict[str, str], str, list[Any]]] = [
        (
            f"{base}/transitions",
            f"{path}/transitions",
            {},
            cursor_scope("analytics-transitions/1", result_id),
            [value],
        ),
        (
            f"{base}/activities",
            f"{path}/activities",
            {},
            cursor_scope("analytics-activities/1", result_id),
            [value],
        ),
        (
            f"{base}/activities/{{node_id}}/executions",
            f"{path}/activities/{node_id}/executions",
            {},
            cursor_scope("analytics-executions/1", result_id, node_id, None),
            [value],
        ),
    ]
    for template, url, params, scope, key in lists:
        response = api.call(
            "GET", template, url, params={**params, "cursor": encode_cursor(key, scope=scope)}
        )
        assert response.status_code == 400, (template, value, response.status_code)
        assert response.json()["type"] == "urn:pulse:problem:invalid-cursor"
        assert_not_echoed(response, value, url)
    # the longest-first cases cursor holds a span, a BigInteger: only 64-bit overflow is refused
    longest = api.call(
        "GET",
        f"{base}/cases",
        f"{path}/cases",
        params={
            "order": "longest",
            "cursor": encode_cursor(
                [value, "a"],
                scope=cursor_scope("analytics-cases/1", result_id, None, False, "longest"),
            ),
        },
    )
    assert longest.status_code == (200 if value < 2**63 else 400), longest.text


def test_a_drill_down_that_outlasts_the_provenance_timeout_is_a_problem(
    api: ContractClient,
    import_dataset: Callable[..., uuid.UUID],  # noqa: F811
    ingestion_settings: Settings,
    queue: InlineDiscoveryQueue,  # noqa: F811
    analytics_queue: InlineAnalyticsQueue,
) -> None:
    dataset = import_dataset(SYNTHETIC / "itsm-small" / "events.csv", "itsm", LIFECYCLE_MAPPING)
    job = analytics_of(api, model_of(api, dataset, "activity"), end_activities=["Close"])
    path = f"/api/v1/analytics/{job['result_id']}"
    activities = get(api, "/api/v1/analytics/{result_id}/activities", f"{path}/activities")
    node_id = activities["items"][0]["nodes"][0]["id"]
    base = "/api/v1/analytics/{result_id}"
    requests = [
        (f"{base}/cases", f"{path}/cases", {"rework": "true"}, CaseRow),
        (f"{base}/cases", f"{path}/cases", {"order": "longest", "status": "open"}, CaseRow),
        (
            f"{base}/activities/{{node_id}}/executions",
            f"{path}/activities/{node_id}/executions",
            {"status": "paired"},
            ExecutionRow,
        ),
        (
            f"{base}/activities/{{node_id}}/rework",
            f"{path}/activities/{node_id}/rework",
            {},
            ReworkRow,
        ),
    ]
    quick = ingestion_settings.model_copy(update={"provenance_timeout_ms": 100})
    app = create_app(quick)
    app.dependency_overrides[get_discovery_queue] = lambda: queue
    app.dependency_overrides[get_analytics_queue] = lambda: analytics_queue
    engine = create_sync_engine(ingestion_settings)
    try:
        with TestClient(app) as client:
            for template, url, params, model in requests:
                # another transaction holds the table, so the read waits for it
                answers: list[Any] = []
                call = threading.Thread(
                    target=lambda a=answers, t=template, u=url, p=params: a.append(
                        ContractClient(client).call("GET", t, u, params=p)
                    )
                )
                with engine.begin() as blocker:
                    blocker.execute(
                        text(f"LOCK TABLE {model.__tablename__} IN ACCESS EXCLUSIVE MODE")
                    )
                    call.start()
                    call.join(3)  # an unbounded query is still waiting here
                call.join()  # ... and is released when the lock is
                (response,) = answers
                assert response.status_code == 503, (url, params, response.status_code)
                assert response.json()["type"] == "urn:pulse:problem:provenance-timeout"
    finally:
        engine.dispose()


# --- identity ------------------------------------------------------------------------------


def test_the_same_log_in_three_formats_gives_one_checksum(
    api: ContractClient,
    import_dataset: Callable[..., uuid.UUID],  # noqa: F811
) -> None:
    manifest = json.loads((SYNTHETIC / "o2c-small" / "manifest.json").read_text())
    checksums = set()
    results = set()
    for fmt in ("csv", "json", "xes"):
        mapping = manifest["mapping"]["xes" if fmt == "xes" else "csv_json"]
        mapping = {k: v for k, v in mapping.items() if k != "attributes"}
        dataset = import_dataset(SYNTHETIC / "o2c-small" / f"events.{fmt}", f"o2c-{fmt}", mapping)
        job = analytics_of(api, model_of(api, dataset), end_activities=["Receive payment"])
        result = get(api, "/api/v1/analytics/{result_id}", f"/api/v1/analytics/{job['result_id']}")
        checksums.add(result["checksum"])
        results.add(result["id"])
    assert len(checksums) == 1  # identical content, identical result
    assert len(results) == 3  # three datasets, three models: three results


def test_each_policy_and_model_names_its_own_result(
    api: ContractClient,
    import_dataset: Callable[..., uuid.UUID],  # noqa: F811
) -> None:
    dataset = _import_fixture(import_dataset, "lifecycle-gaps")
    by_activity = model_of(api, dataset, "activity")
    by_lifecycle = model_of(api, dataset, "activity_lifecycle")
    ids = {
        analytics_of(api, by_activity)["result_id"],
        analytics_of(api, by_activity, resources="ignore")["result_id"],
        analytics_of(api, by_activity, end_activities=["Close"])["result_id"],
        analytics_of(api, by_lifecycle)["result_id"],
    }
    assert len(ids) == 4


# --- jobs: concurrency, duplicates, fencing, retries (ADR-0030) ----------------------------


def _pending(settings: Settings, model: str, config: AnalyticsConfig | None = None) -> uuid.UUID:
    async def run() -> uuid.UUID:
        engine = create_async_engine(settings)
        try:
            async with create_sessionmaker(engine)() as session:
                job, _ = await service.request_analytics(
                    session,
                    settings,
                    RecordingQueue(),
                    uuid.UUID(model),
                    config or AnalyticsConfig(),
                )
                return job.id
        finally:
            await engine.dispose()

    return asyncio.run(run())


def _job(engine: Engine, job_id: uuid.UUID) -> AnalyticsJob | None:
    with Session(engine) as session:
        return session.get(AnalyticsJob, job_id)


def _result_count(engine: Engine) -> int:
    with Session(engine) as session:
        return int(session.scalar(select(func.count()).select_from(AnalyticsResult)) or 0)


@pytest.fixture
def lifecycle_model(api: ContractClient, import_dataset: Callable[..., uuid.UUID]) -> str:  # noqa: F811
    return model_of(api, _import_fixture(import_dataset, "lifecycle-pairs"))


def test_concurrent_identical_requests_share_one_job(
    ingestion_settings: Settings, lifecycle_model: str, sync_engine: Engine
) -> None:
    sent = RecordingQueue()

    async def request() -> uuid.UUID:
        engine = create_async_engine(ingestion_settings)
        try:
            async with create_sessionmaker(engine)() as session:
                job, _ = await service.request_analytics(
                    session, ingestion_settings, sent, uuid.UUID(lifecycle_model), AnalyticsConfig()
                )
                return job.id
        finally:
            await engine.dispose()

    async def race() -> set[uuid.UUID]:
        return set(await asyncio.gather(*(request() for _ in range(8))))

    assert len(asyncio.run(race())) == 1
    assert len(sent.sent) == 1


def test_concurrent_workers_compute_a_job_once(
    ingestion_settings: Settings, lifecycle_model: str, sync_engine: Engine
) -> None:
    job_id = _pending(ingestion_settings, lifecycle_model)
    outcomes: list[Outcome] = []

    def work() -> None:
        outcomes.append(AnalyticsPipeline(sync_engine, ingestion_settings).run(job_id))

    threads = [threading.Thread(target=work) for _ in range(4)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=60)
    assert outcomes.count(Outcome.COMPLETED) == 1
    assert set(outcomes) <= {Outcome.COMPLETED, Outcome.BUSY, Outcome.SKIPPED}
    assert _result_count(sync_engine) == 1


def test_a_duplicate_delivery_is_skipped(
    ingestion_settings: Settings, lifecycle_model: str, sync_engine: Engine
) -> None:
    job_id = _pending(ingestion_settings, lifecycle_model)
    pipeline = AnalyticsPipeline(sync_engine, ingestion_settings)
    assert (pipeline.run(job_id), pipeline.run(job_id)) == (Outcome.COMPLETED, Outcome.SKIPPED)
    assert _result_count(sync_engine) == 1


def test_a_stage_that_outlasts_its_lease_is_fenced_at_publication(
    ingestion_settings: Settings,
    lifecycle_model: str,
    sync_engine: Engine,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    job_id = _pending(ingestion_settings, lifecycle_model)
    real = analyse_ordered

    def slow(*args: Any, **kwargs: Any) -> Any:
        with sync_engine.begin() as connection:
            connection.execute(
                update(AnalyticsJob).values(lease_expires_at=func.now() - text("interval '1 s'"))
            )
            assert claim(connection, job_id, "worker-b", 300) is not None
        return real(*args, **kwargs)

    monkeypatch.setattr(analytics_pipeline, "analyse_ordered", slow)
    stale = AnalyticsPipeline(sync_engine, ingestion_settings, owner="worker-a").run(job_id)
    monkeypatch.setattr(analytics_pipeline, "analyse_ordered", real)
    assert stale is Outcome.SKIPPED
    assert _result_count(sync_engine) == 0
    with sync_engine.begin() as connection:
        connection.execute(
            update(AnalyticsJob).values(lease_expires_at=func.now() - text("interval '1 s'"))
        )
    assert AnalyticsPipeline(sync_engine, ingestion_settings).run(job_id) is Outcome.COMPLETED
    job = _job(sync_engine, job_id)
    assert job is not None
    assert (job.status, job.attempts) == (AnalyticsStatus.COMPLETED, 3)
    assert _result_count(sync_engine) == 1


def test_a_transient_error_releases_the_job_for_the_retry(
    ingestion_settings: Settings,
    lifecycle_model: str,
    sync_engine: Engine,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    job_id = _pending(ingestion_settings, lifecycle_model)

    def flaky(*args: Any) -> Any:
        monkeypatch.setattr(analytics_pipeline, "read_analysis_events", read_analysis_events)
        raise OperationalError("COPY", {}, Exception("connection reset"))

    monkeypatch.setattr(analytics_pipeline, "read_analysis_events", flaky)
    with pytest.raises(OperationalError):
        AnalyticsPipeline(sync_engine, ingestion_settings).run(job_id)
    assert AnalyticsPipeline(sync_engine, ingestion_settings).run(job_id) is Outcome.COMPLETED


def test_attempts_are_bounded(
    ingestion_settings: Settings, lifecycle_model: str, sync_engine: Engine
) -> None:
    job_id = _pending(ingestion_settings, lifecycle_model)
    with sync_engine.begin() as connection:
        connection.execute(
            update(AnalyticsJob).values(attempts=ingestion_settings.analytics_max_attempts)
        )
    assert AnalyticsPipeline(sync_engine, ingestion_settings).run(job_id) is Outcome.FAILED
    assert (_job(sync_engine, job_id) or AnalyticsJob()).error_code == "attempts_exhausted"


# --- deletion, versions, limits and invariants ---------------------------------------------


def _delete_dataset(engine: Engine, dataset: uuid.UUID) -> None:
    with engine.begin() as connection:
        connection.execute(text("DELETE FROM dataset WHERE id = :id"), {"id": dataset})


def test_deleting_the_dataset_removes_its_results_and_observations(
    api: ContractClient,
    import_dataset: Callable[..., uuid.UUID],  # noqa: F811
    sync_engine: Engine,
) -> None:
    dataset = _import_fixture(import_dataset, "lifecycle-pairs")
    analytics_of(api, model_of(api, dataset), end_activities=["Ship"])
    assert _result_count(sync_engine) == 1
    _delete_dataset(sync_engine, dataset)
    assert _result_count(sync_engine) == 0
    with Session(sync_engine) as session:
        for table in (CaseRow, ExecutionRow, AnalyticsJob):
            assert session.scalar(select(func.count()).select_from(table)) == 0


def test_a_dataset_deleted_before_the_job_leaves_nothing(
    ingestion_settings: Settings,
    api: ContractClient,
    import_dataset: Callable[..., uuid.UUID],  # noqa: F811
    sync_engine: Engine,
) -> None:
    dataset = _import_fixture(import_dataset, "lifecycle-pairs")
    job_id = _pending(ingestion_settings, model_of(api, dataset))
    _delete_dataset(sync_engine, dataset)
    assert AnalyticsPipeline(sync_engine, ingestion_settings).run(job_id) is Outcome.SKIPPED
    assert _job(sync_engine, job_id) is None
    assert _result_count(sync_engine) == 0


class _DeletionWaits(AnalyticsPipeline):
    """A deletion arrives during publication: it waits for the lock, then cascades."""

    dataset: uuid.UUID
    deleter: threading.Thread | None = None

    def _publish(self, connection: Any, job: Any, result: Any, checksum: str) -> uuid.UUID:
        self.deleter = threading.Thread(target=_delete_dataset, args=(self.engine, self.dataset))
        self.deleter.start()
        self.deleter.join(timeout=1)
        assert self.deleter.is_alive()
        return super()._publish(connection, job, result, checksum)


def test_a_deletion_during_publication_waits_and_then_removes_the_result(
    ingestion_settings: Settings,
    api: ContractClient,
    import_dataset: Callable[..., uuid.UUID],  # noqa: F811
    sync_engine: Engine,
) -> None:
    dataset = _import_fixture(import_dataset, "lifecycle-pairs")
    job_id = _pending(ingestion_settings, model_of(api, dataset))
    pipeline = _DeletionWaits(sync_engine, ingestion_settings)
    pipeline.dataset = dataset
    assert pipeline.run(job_id) is Outcome.COMPLETED
    assert pipeline.deleter is not None
    pipeline.deleter.join(timeout=10)
    assert _result_count(sync_engine) == 0


def test_a_job_for_another_algorithm_version_fails_explicitly(
    ingestion_settings: Settings, lifecycle_model: str, sync_engine: Engine
) -> None:
    job_id = _pending(ingestion_settings, lifecycle_model)
    with sync_engine.begin() as connection:
        connection.execute(update(AnalyticsJob).values(algorithm_version="0.9.0"))
    assert AnalyticsPipeline(sync_engine, ingestion_settings).run(job_id) is Outcome.FAILED
    assert (_job(sync_engine, job_id) or AnalyticsJob()).error_code == "algorithm_version_mismatch"


@pytest.mark.parametrize(
    ("column", "code"),
    [("dataset_fingerprint", "dataset_changed"), ("model_checksum", "model_changed")],
)
def test_a_job_whose_inputs_changed_fails_explicitly(
    ingestion_settings: Settings, lifecycle_model: str, sync_engine: Engine, column: str, code: str
) -> None:
    job_id = _pending(ingestion_settings, lifecycle_model)
    with sync_engine.begin() as connection:
        connection.execute(update(AnalyticsJob).values({column: "0" * 64}))
    assert AnalyticsPipeline(sync_engine, ingestion_settings).run(job_id) is Outcome.FAILED
    assert (_job(sync_engine, job_id) or AnalyticsJob()).error_code == code
    assert _result_count(sync_engine) == 0


def test_models_from_another_discovery_version_are_refused(
    api: ContractClient,
    ingestion_settings: Settings,
    lifecycle_model: str,
    sync_engine: Engine,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    job_id = _pending(ingestion_settings, lifecycle_model)  # requested while supported
    monkeypatch.setattr("pulse.modules.analytics.engine.config.SUPPORTED_MODELS", frozenset())
    monkeypatch.setattr(service, "SUPPORTED_MODELS", frozenset())
    assert AnalyticsPipeline(sync_engine, ingestion_settings).run(job_id) is Outcome.FAILED
    assert (_job(sync_engine, job_id) or AnalyticsJob()).error_code == "model_version_unsupported"
    refused = api.call(
        "POST",
        "/api/v1/models/{model_id}/analytics",
        f"/api/v1/models/{lifecycle_model}/analytics",
        json={},
    )
    assert refused.status_code == 422
    assert refused.json()["type"] == "urn:pulse:problem:model-not-supported"


def test_event_limits_are_enforced_at_request_and_in_the_job(
    ingestion_settings: Settings,
    lifecycle_model: str,
    sync_engine: Engine,
    queue: InlineDiscoveryQueue,  # noqa: F811
    analytics_queue: InlineAnalyticsQueue,
) -> None:
    job_id = _pending(ingestion_settings, lifecycle_model)
    small = ingestion_settings.model_copy(update={"analytics_max_events": 10})
    assert AnalyticsPipeline(sync_engine, small).run(job_id) is Outcome.FAILED
    assert (_job(sync_engine, job_id) or AnalyticsJob()).error_code == "too_many_events"
    app = create_app(small)
    app.dependency_overrides[get_analytics_queue] = lambda: analytics_queue
    with TestClient(app) as client:
        refused = ContractClient(client).call(
            "POST",
            "/api/v1/models/{model_id}/analytics",
            f"/api/v1/models/{lifecycle_model}/analytics",
            json={},
        )
    assert refused.status_code == 422
    assert refused.json()["type"] == "urn:pulse:problem:dataset-too-large"


def test_events_that_do_not_reproduce_the_model_are_never_stored(
    ingestion_settings: Settings,
    lifecycle_model: str,
    sync_engine: Engine,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    job_id = _pending(ingestion_settings, lifecycle_model)

    def missing_one(*args: Any) -> Any:
        return read_analysis_events(*args).slice(1)

    monkeypatch.setattr(analytics_pipeline, "read_analysis_events", missing_one)
    assert AnalyticsPipeline(sync_engine, ingestion_settings).run(job_id) is Outcome.FAILED
    assert (_job(sync_engine, job_id) or AnalyticsJob()).error_code == "invariant_violation"
    assert _result_count(sync_engine) == 0


def test_a_result_that_breaks_an_invariant_is_never_stored(
    ingestion_settings: Settings,
    lifecycle_model: str,
    sync_engine: Engine,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    job_id = _pending(ingestion_settings, lifecycle_model)
    monkeypatch.setattr(analytics_pipeline, "violations", lambda result, model: ["counts are off"])
    assert AnalyticsPipeline(sync_engine, ingestion_settings).run(job_id) is Outcome.FAILED
    assert (_job(sync_engine, job_id) or AnalyticsJob()).error_code == "invariant_violation"
    assert _result_count(sync_engine) == 0


def test_stored_results_are_immutable(
    api: ContractClient, lifecycle_model: str, sync_engine: Engine
) -> None:
    analytics_of(api, lifecycle_model, end_activities=["Ship"])
    for statement in (
        "UPDATE analytics_result SET checksum = 'x'",
        "UPDATE analytics_transition SET pairs = 0",
        "UPDATE analytics_activity SET executions = 0",
        "UPDATE analytics_case SET span_us = 0",
        "UPDATE analytics_execution SET duration_us = 0",
        "UPDATE analytics_rework SET executions = 0",
    ):
        with pytest.raises(DBAPIError, match="immutable"), sync_engine.begin() as connection:
            connection.execute(text(statement))


# --- recovery and the Celery tasks ----------------------------------------------------------


def test_a_lost_message_is_handed_over_by_the_reconciler(
    ingestion_settings: Settings, lifecycle_model: str, sync_engine: Engine
) -> None:
    job_id = _pending(ingestion_settings, lifecycle_model)
    sent = RecordingQueue()
    assert JOBS.requeue_stale(sync_engine, sent, grace_seconds=0) == (1, 0)
    assert sent.sent == [job_id]


def test_the_tasks_run_analytics_and_reconciliation(
    ingestion_settings: Settings,
    lifecycle_model: str,
    sync_engine: Engine,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(tasks, "_engine", lambda: sync_engine)
    monkeypatch.setattr(tasks, "get_settings", lambda: ingestion_settings)
    monkeypatch.setattr(tasks, "AnalyticsQueue", lambda _app: RecordingQueue())
    job_id = _pending(ingestion_settings, lifecycle_model)
    assert tasks.run_analytics.apply(args=(str(job_id),)).get() == "completed"
    assert tasks.run_analytics.apply(args=(str(job_id),)).get() == "skipped"
    assert tasks.reconcile_analytics.apply().get() == {"requeued_pending": 0, "requeued_expired": 0}


def test_unrecorded_lifecycles_never_produce_a_processing_time(
    api: ContractClient,
    import_dataset: Callable[..., uuid.UUID],  # noqa: F811
) -> None:
    dataset = import_dataset(SYNTHETIC / "itsm-small" / "events.csv", "itsm", LIFECYCLE_MAPPING)
    job = analytics_of(api, model_of(api, dataset), end_activities=["Close"])
    path = f"/api/v1/analytics/{job['result_id']}"
    for activity in _pages(api, "/api/v1/analytics/{result_id}/activities", f"{path}/activities"):
        assert activity["processing"] == {
            "available": False,
            "reason": "no_start_events",
            "considered": 0,
            "eligible": 0,
            "excluded": {},
            "distribution": None,
        }
        assert activity["waiting"]["available"] is False


def test_the_policies_engine_and_config_agree(lifecycle_model: str) -> None:
    config = AnalyticsConfig(
        CompletionPolicy(("b", "a", "a")), LifecyclePolicy(ResourcePolicy.IGNORE)
    )
    assert config.normalized()["completion"]["end_activities"] == ["a", "b"]
    assert AnalyticsConfig.from_normalized(config.normalized()) == config


# --- Phase 04.1: the upgrade to 1.1.0, waiting-time provenance, and 32-bit cursor bounds --------

FIXTURE_1_0_0 = Path(__file__).resolve().parents[1] / "fixtures" / "analytics-1.0.0"


def _normalized(connection: Any, row: dict[str, Any]) -> str:
    """A row as PostgreSQL renders it: the form that is compared, never Python's."""
    return str(
        connection.execute(
            text("SELECT CAST(:row AS jsonb)::text"), {"row": json.dumps(row)}
        ).scalar_one()
    )


def _stored_rows(connection: Any, table: str) -> list[str]:
    return list(
        connection.execute(
            text(f'SELECT to_jsonb(t)::text FROM "{table}" t')  # noqa: S608  # a name from the schema
        ).scalars()
    )


def _insert_recorded_rows(engine: Engine, tables: list[dict[str, Any]]) -> dict[str, list[str]]:
    """Insert the recorded rows as they are, parents first, and return them as PostgreSQL
    renders them. No trigger is disabled. One trigger refuses events of a published dataset
    (ADR-0014), so the dataset row goes in staging, as the import writes it, and is published,
    to the recorded row, once its events are in."""
    staging = {"state": "staging", "version": None, "published_at": None}
    allowed = set(AnalyticsResult.metadata.tables)
    with engine.begin() as connection:
        for table in tables:
            assert table["table"] in allowed
            for row in table["rows"]:
                connection.execute(
                    text(
                        f'INSERT INTO "{table["table"]}" '  # noqa: S608  # checked just above
                        f'SELECT * FROM jsonb_populate_record(NULL::"{table["table"]}", '
                        "CAST(:row AS jsonb))"
                    ),
                    {"row": json.dumps({**row, **staging} if table["table"] == "dataset" else row)},
                )
        for table in tables:
            if table["table"] == "dataset":
                for row in table["rows"]:
                    connection.execute(
                        text(
                            "UPDATE dataset SET state = r.state, version = r.version, "
                            "published_at = r.published_at "
                            "FROM jsonb_populate_record(NULL::dataset, CAST(:row AS jsonb)) r "
                            "WHERE dataset.id = r.id"
                        ),
                        {"row": json.dumps(row)},
                    )
        inserted = {
            table["table"]: sorted(_normalized(connection, row) for row in table["rows"])
            for table in tables
        }
        for name, expected in inserted.items():  # the insert reproduced every row exactly
            assert sorted(_stored_rows(connection, name)) == expected, name
    return inserted


def test_a_result_computed_by_the_1_0_0_code_is_served_as_stored_and_never_recomputed(
    api: ContractClient,
    sync_engine: Engine,
    queue: InlineDiscoveryQueue,  # noqa: F811
    analytics_queue: InlineAnalyticsQueue,
) -> None:
    """ADR-0038 / GX-1, the owner's G2 condition: the rows and responses in
    ``fixtures/analytics-1.0.0`` were written by the real 1.0.0 implementation (commit
    f31b7d3, see its README) and are inserted untouched into this session's own database.
    The current code must give every recorded response back as it was, without enqueueing
    or computing anything; a request made now names a new 1.1.0 result beside them."""
    from pulse.modules.analytics.engine.config import ALGORITHM_VERSION  # noqa: PLC0415

    assert ALGORITHM_VERSION != "1.0.0"  # this is not the code that computed the fixtures
    rows = json.loads((FIXTURE_1_0_0 / "rows.json").read_text())
    recorded = json.loads((FIXTURE_1_0_0 / "responses.json").read_text())["requests"]
    assert rows["algorithm_version"] == "1.0.0"
    old = {item["result_id"]: item for item in rows["results"]}
    assert len(old) == 2

    # 1. The rows as they were recorded, in this session's own database.
    inserted = _insert_recorded_rows(sync_engine, rows["tables"])

    def counts() -> tuple[int, int, int, int]:
        with sync_engine.connect() as connection:
            return (
                len(analytics_queue.sent),
                len(queue.sent),
                connection.execute(text("SELECT count(*) FROM analytics_job")).scalar_one(),
                connection.execute(text("SELECT count(*) FROM discovery_job")).scalar_one(),
            )

    # 2. Every response of the current API equals the recorded 1.0.0 body. No field is
    # normalised: none differs, and a legitimate difference would have to be listed here.
    before = counts()
    assert len(recorded) > 100  # every result, case, activity, execution, rework, pair, ...
    for request in recorded:
        response = api.call("GET", request["template"], request["path"], params=request["params"])
        assert response.status_code == request["status"], request["path"]
        assert response.json() == request["body"], (request["path"], request["params"])

    # 3. E1 is undetermined in the served result, under both policies. The 1.1.0 engine
    # computes its cases afresh, so a recomputing read would not give this.
    for item in old.values():
        served = get(api, "/api/v1/analytics/{result_id}", f"/api/v1/analytics/{item['result_id']}")
        assert served["algorithm_version"] == "1.0.0"
        assert "last_instant_tie" not in served["config"]["temporal"]
        cases = _pages(
            api,
            "/api/v1/analytics/{result_id}/cases",
            f"/api/v1/analytics/{item['result_id']}/cases",
        )
        by_case = {case["case_id"]: case for case in cases}
        assert by_case["E1"]["status"] == "undetermined", item["policy"]
        assert by_case["E1"]["status_reason"] == "tied_last_events"

    # 4. Reading enqueued nothing, created no job and sent no message.
    assert counts() == before

    # 5. The same request now names a new 1.1.0 result, kept beside the old one.
    listed_before = get(
        api,
        "/api/v1/models/{model_id}/analytics",
        f"/api/v1/models/{rows['model_id']}/analytics",
    )
    assert {r["id"] for r in listed_before} == set(old)
    created: dict[str, str] = {}
    for item in rows["results"]:
        sent = len(analytics_queue.sent)
        again = api.call(
            "POST",
            "/api/v1/models/{model_id}/analytics",
            f"/api/v1/models/{rows['model_id']}/analytics",
            json={"end_activities": ["Close"], "resources": item["policy"]},
        )
        assert again.status_code == 202, again.text  # created, not served from the 1.0.0 result
        assert len(analytics_queue.sent) == sent + 1
        job = again.json()
        assert job["status"] == "completed"
        assert job["algorithm_version"] == "1.1.0"
        assert job["result_id"] not in (None, *old)
        created[item["policy"]] = job["result_id"]
        new_cases = _pages(
            api,
            "/api/v1/analytics/{result_id}/cases",
            f"/api/v1/analytics/{job['result_id']}/cases",
        )
        # The only 1.1.0 status asserted: E1 is complete there, undetermined in the 1.0.0 result.
        assert {c["case_id"]: c["status"] for c in new_cases}["E1"] == "complete"
        repeated = api.call(
            "POST",
            "/api/v1/models/{model_id}/analytics",
            f"/api/v1/models/{rows['model_id']}/analytics",
            json={"end_activities": ["Close"], "resources": item["policy"]},
        )
        assert repeated.status_code == 200  # the identity is deterministic: no third result
        assert repeated.json()["result_id"] == job["result_id"]
    assert len(set(created.values())) == 2
    listed = get(
        api,
        "/api/v1/models/{model_id}/analytics",
        f"/api/v1/models/{rows['model_id']}/analytics",
    )
    assert {(r["id"], r["algorithm_version"]) for r in listed} == {
        *((rid, "1.0.0") for rid in old),
        *((rid, "1.1.0") for rid in created.values()),
    }

    # The stored results still answer as recorded (the model's list is the one that grew).
    for request in recorded:
        if request["template"] != "/api/v1/models/{model_id}/analytics":
            response = api.call(
                "GET", request["template"], request["path"], params=request["params"]
            )
            assert response.json() == request["body"], (request["path"], request["params"])

    # 6. Every stored 1.0.0 row, in every table, equals the inserted row; nothing of the
    # old results was changed or removed, and what was added belongs to the new results.
    new_ids = set(created.values())
    with sync_engine.connect() as connection:
        for name, expected in inserted.items():
            current = _stored_rows(connection, name)
            assert set(expected) <= set(current), name
            assert len(current) == len(set(current))
            extra = [json.loads(row) for row in set(current) - set(expected)]
            if name in ("analytics_job", "analytics_result"):
                assert all(row["algorithm_version"] == "1.1.0" for row in extra), name
                assert len(extra) == 2, name
            elif name.startswith("analytics_"):
                assert all(str(row["result_id"]) in new_ids for row in extra), name
            else:
                assert not extra, name


def test_a_waiting_time_cites_the_event_the_engine_measured_it_from(
    api: ContractClient,
    lifecycle_model: str,
    sync_engine: Engine,
) -> None:
    """`previous_completion` is the engine's own `previous_event_id`, and that event is a real
    finished event of the case from which the stated waiting time follows (ADR-0012, TB-08)."""
    job = analytics_of(api, lifecycle_model, end_activities=["Ship"])
    result_id = uuid.UUID(job["result_id"])
    path = f"/api/v1/analytics/{result_id}"
    base = "/api/v1/analytics/{result_id}"
    served: dict[tuple[str, str | None, str | None], dict[str, Any]] = {}
    for activity in _pages(api, f"{base}/activities", f"{path}/activities"):
        for node in activity["nodes"]:
            for row in _pages(
                api,
                f"{base}/activities/{{node_id}}/executions",
                f"{path}/activities/{node['id']}/executions",
            ):
                start, complete = row["start"], row["complete"]
                served[
                    (
                        row["case_id"],
                        start["event_id"] if start else None,
                        complete["event_id"] if complete else None,
                    )
                ] = row
    assert served

    def moment(value: str) -> datetime:
        return datetime.fromisoformat(value)

    def text_id(value: uuid.UUID | None) -> str | None:
        return str(value) if value else None

    with Session(sync_engine) as session:
        result_row = session.get(AnalyticsResult, result_id)
        assert result_row is not None
        stored = {
            (r.case_id, text_id(r.start_event_id), text_id(r.complete_event_id)): r
            for r in session.scalars(
                select(ExecutionRow).where(ExecutionRow.result_id == result_id)
            )
        }
        assert set(stored) == set(served)
        events = {
            str(e.event_id): e
            for e in session.scalars(select(Event).where(Event.dataset_id == result_row.dataset_id))
        }
    cited = 0
    for key, row in served.items():
        previous = row["previous_completion"]
        engine_row = stored[key]
        if previous is None:
            assert engine_row.previous_event_id is None
            assert row["waiting_us"] is None, key
            continue
        cited += 1
        # the API cites the event the engine used ...
        assert previous["event_id"] == str(engine_row.previous_event_id), key
        event = events[previous["event_id"]]
        # ... a finished event of the same case, at the time it states ...
        assert event.case_id == row["case_id"]
        assert event.lifecycle is None or event.lifecycle.value == "complete"
        assert moment(previous["timestamp"]) == event.timestamp
        # ... from which the waiting time is the difference to the execution's start
        start = moment(row["start"]["timestamp"])
        assert row["waiting_us"] == (start - event.timestamp) // timedelta(microseconds=1), key
        assert row["waiting_us"] >= 0
        # ... and it is the latest finished event of the case up to that start (other than the
        # execution's own complete): no later finished event of the case lies before it.
        earlier = [
            e
            for e in events.values()
            if e.case_id == event.case_id
            and (e.lifecycle is None or e.lifecycle.value == "complete")
            and str(e.event_id) != row["complete"]["event_id"]
            and e.timestamp <= start
        ]
        assert event.timestamp == max(e.timestamp for e in earlier), key
    assert cited >= 5
    # a hand-checked case of lifecycle-pairs: P1's Pack starts at 09:45, 15 minutes after
    # P1's Pick completed at 09:30.
    pack = next(r for k, r in served.items() if k[0] == "P1" and r["activity"] == "Pack")
    pick_complete = events[pack["previous_completion"]["event_id"]]
    assert (pick_complete.activity, pick_complete.timestamp.isoformat()) == (
        "Pick",
        "2026-03-02T09:30:00+00:00",
    )
    assert pack["waiting_us"] == 15 * 60 * 1_000_000


def test_the_largest_32_bit_position_is_a_valid_cursor_on_every_integer_keyed_list(
    api: ContractClient,
    import_dataset: Callable[..., uuid.UUID],  # noqa: F811
) -> None:
    """2**31 - 1 is the largest value of an Integer column: valid, an empty page, never a 400
    (the bound of TB-07 is not off by one) on analytics and on discovery."""
    dataset = import_dataset(SYNTHETIC / "itsm-small" / "events.csv", "itsm", LIFECYCLE_MAPPING)
    model = model_of(api, dataset, "activity")
    job = analytics_of(api, model, end_activities=["Close"])
    result_id = job["result_id"]
    path = f"/api/v1/analytics/{result_id}"
    activities = get(api, "/api/v1/analytics/{result_id}/activities", f"{path}/activities")
    node_id = uuid.UUID(activities["items"][0]["nodes"][0]["id"])
    base = "/api/v1/analytics/{result_id}"
    largest = 2**31 - 1
    models = "/api/v1/models/{model_id}"
    lists = [
        (
            f"{base}/transitions",
            f"{path}/transitions",
            cursor_scope("analytics-transitions/1", result_id),
        ),
        (
            f"{base}/activities",
            f"{path}/activities",
            cursor_scope("analytics-activities/1", result_id),
        ),
        (
            f"{base}/activities/{{node_id}}/executions",
            f"{path}/activities/{node_id}/executions",
            cursor_scope("analytics-executions/1", result_id, node_id, None),
        ),
        (
            f"{models}/activities",
            f"/api/v1/models/{model}/activities",
            cursor_scope("model-activities/1", model, None),
        ),
        (
            f"{models}/transitions",
            f"/api/v1/models/{model}/transitions",
            cursor_scope("model-transitions/1", model),
        ),
    ]
    for template, url, scope in lists:
        page = get(api, template, url, cursor=encode_cursor([largest], scope=scope))
        assert page["items"] == [], url
        assert page["next_cursor"] is None, url
    # the longest-first cases list keys on a span: 2**31 - 1 is a valid span there too
    longest = get(
        api,
        f"{base}/cases",
        f"{path}/cases",
        order="longest",
        cursor=encode_cursor(
            [largest, "a"],
            scope=cursor_scope("analytics-cases/1", result_id, None, False, "longest"),
        ),
    )
    assert all(item["span_us"] <= largest for item in longest["items"])


@pytest.mark.parametrize("span", [-1, -(2**31), -(2**63)])
def test_a_negative_longest_first_cursor_is_refused(
    api: ContractClient,
    import_dataset: Callable[..., uuid.UUID],  # noqa: F811
    span: int,
) -> None:
    dataset = import_dataset(SYNTHETIC / "itsm-small" / "events.csv", "itsm", LIFECYCLE_MAPPING)
    job = analytics_of(api, model_of(api, dataset, "activity"), end_activities=["Close"])
    result_id = job["result_id"]
    refused = api.call(
        "GET",
        "/api/v1/analytics/{result_id}/cases",
        f"/api/v1/analytics/{result_id}/cases",
        params={
            "order": "longest",
            "cursor": encode_cursor(
                [span, "a"],
                scope=cursor_scope("analytics-cases/1", result_id, None, False, "longest"),
            ),
        },
    )
    assert refused.status_code == 400, refused.text
    assert refused.json()["type"] == "urn:pulse:problem:invalid-cursor"
    assert_not_echoed(refused, span, f"/api/v1/analytics/{result_id}/cases")
