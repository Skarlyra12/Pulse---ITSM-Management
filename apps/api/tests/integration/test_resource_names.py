"""How every read of the API shows a resource, against real PostgreSQL (ADR-0048).

One synthetic log is imported, discovered, analysed, grouped into variants, checked against
a model of one step, analysed for its handovers and evaluated under an SLA rule, and imported
again with one record that is rejected. The stored results are then read with resource names
recorded and with them pseudonymised.
"""

import csv
import json
import uuid
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import Engine
from test_analytics import InlineAnalyticsQueue
from test_discovery import (  # noqa: F401  # fixtures and helpers shared with discovery
    SYNTHETIC,
    InlineDiscoveryQueue,
    RecordingQueue,
    import_dataset,
)
from test_ingestion_api import ContractClient
from test_variants import InlineVariantQueue

from pulse.config import LogFormat, ResourceNames, Settings
from pulse.leasing import Outcome
from pulse.main import create_app
from pulse.modules.analytics.api import get_analytics_queue
from pulse.modules.conformance.api import get_conformance_queue
from pulse.modules.conformance.pipeline import ConformancePipeline
from pulse.modules.discovery.api import get_discovery_queue
from pulse.modules.ingestion.pipeline import IngestionPipeline
from pulse.modules.organization.api import get_organization_queue
from pulse.modules.organization.pipeline import OrganizationPipeline
from pulse.modules.variants.api import get_variants_queue

pytestmark = pytest.mark.integration

# Made up and put together here: no key stands in the file.
KEY = "-".join(["made", "up"] * 5)

LOG = SYNTHETIC / "o2c-small"
EVENTS = "/api/v1/datasets/{dataset_id}/events"
ACTIVITY_EVENTS = "/api/v1/models/{model_id}/activities/{node_id}/events"
TRANSITION_PAIRS = "/api/v1/models/{model_id}/transitions/{edge_id}/pairs"
EXECUTIONS = "/api/v1/analytics/{result_id}/activities/{node_id}/executions"
ELAPSED_PAIRS = "/api/v1/analytics/{result_id}/transitions/{edge_id}/pairs"
# The operations that send a recorded resource (design package of Phase 07, section 4).
CARRY_RESOURCES = {EVENTS, ACTIVITY_EVENTS, TRANSITION_PAIRS, EXECUTIONS, ELAPSED_PAIRS}
# The lists of an organisational analysis send a resource's label, and no event ID beside it.
ORGANIZATION_LISTS = {
    "/api/v1/organization-results/{result_id}/resources",
    "/api/v1/organization-results/{result_id}/pairs",
    "/api/v1/organization-results/{result_id}/cases",
    "/api/v1/organization-results/{result_id}/handovers",
}

Import = Callable[..., uuid.UUID]

# A model of the first step alone: every case deviates from it, so its forms have alignments.
ONE_STEP_MODEL = {
    "format": "pulse-process-model",
    "version": 1,
    "name": "Order entry only",
    "model": {"activity": "Create order"},
}

# A rule that applies to every case, between the first and the last activity of the process.
PAID_IN_THIRTY_DAYS = {
    "format": "pulse-sla-rule",
    "version": 1,
    "name": "Paid within thirty days",
    "applies_to": [],
    "start": {"activity": "Create order"},
    "end": {"activity": "Receive payment"},
    "within_seconds": 2_592_000,
}


@dataclass(frozen=True)
class Seeded:
    settings: Settings
    dataset: str
    twin: str  # the same events, imported as a second dataset
    model: str
    started_node: str  # "Pick goods", start
    completed_node: str  # "Pick goods", complete
    repeated_node: str  # "Send payment reminder": some cases run it more than once
    edge: str  # "Create order" to "Check credit"
    discovery: str
    analytics_job: str
    analytics: str
    variant_job: str
    grouping: str
    comparison: str
    clustering: str
    representative: int
    reference_model: str
    conformance_job: str
    conformance: str
    organization_job: str
    organization: str
    sla_rule: str
    evaluation: str
    ingestion: str  # of the twin, so that it has a rejected record to list
    case: str

    def pseudonymised(self) -> Settings:
        """The same deployment with the setting on, logging all that it can."""
        return self.settings.model_copy(
            update={
                "resource_names": ResourceNames.PSEUDONYMISED,
                "resource_pseudonym_key": SecretStr(KEY),
                "log_level": "DEBUG",
                "log_format": LogFormat.JSON,
            }
        )


@contextmanager
def reading(settings: Settings) -> Iterator[ContractClient]:
    with TestClient(create_app(settings)) as client:
        yield ContractClient(client)


def get(api: ContractClient, template: str, params: dict[str, Any], **path: Any) -> Any:
    response = api.call("GET", template, template.format(**path), params=params)
    assert response.status_code == 200, (template, response.text)
    return response.json()


def done(api: ContractClient, template: str, **kwargs: Any) -> dict[str, Any]:
    """A request for a computation that an inline queue has finished."""
    path = kwargs.pop("path")
    response = api.call("POST", template, template.format(**path), **kwargs)
    assert response.status_code in (200, 202), response.text
    job: dict[str, Any] = response.json()
    assert job["status"] == "completed", job
    return job


@pytest.fixture
def seeded(
    ingestion_settings: Settings,
    sync_engine: Engine,
    import_dataset: Import,  # noqa: F811
    submit_job: Import,
    tmp_path: Path,
) -> Iterator[Seeded]:
    mapping = json.loads((LOG / "manifest.json").read_text())["mapping"]["csv_json"]
    dataset = str(import_dataset(LOG / "events.csv", "o2c", mapping))

    # The same log with one record more, which names no activity and is therefore rejected.
    lines = (LOG / "events.csv").read_text(encoding="utf-8").splitlines()
    lines.append(",".join("X" if column == "case_id" else "" for column in lines[0].split(",")))
    longer = tmp_path / "events.csv"
    longer.write_text("\n".join(lines) + "\n", encoding="utf-8")
    options = {"dataset_name": "o2c-twin", "mapping": mapping, "policy": "permissive"}
    twin_job = str(submit_job(longer, options))
    IngestionPipeline(sync_engine, ingestion_settings).run(uuid.UUID(twin_job))

    discovery_queue = InlineDiscoveryQueue(ingestion_settings)
    analytics_queue = InlineAnalyticsQueue(ingestion_settings)
    variant_queue = InlineVariantQueue(ingestion_settings)
    conformance_queue = RecordingQueue()
    organization_queue = RecordingQueue()
    # With room for two variants only, the clustering has a cluster and leaves variants out.
    app = create_app(ingestion_settings.model_copy(update={"variants_cluster_max_variants": 2}))
    app.dependency_overrides[get_discovery_queue] = lambda: discovery_queue
    app.dependency_overrides[get_analytics_queue] = lambda: analytics_queue
    app.dependency_overrides[get_variants_queue] = lambda: variant_queue
    app.dependency_overrides[get_conformance_queue] = lambda: conformance_queue
    app.dependency_overrides[get_organization_queue] = lambda: organization_queue

    with TestClient(app) as client:
        api = ContractClient(client)
        discovery = done(
            api,
            "/api/v1/datasets/{dataset_id}/discoveries",
            path={"dataset_id": dataset},
            json={},
        )
        model = discovery["model_id"]
        nodes = get(api, "/api/v1/models/{model_id}/activities", {}, model_id=model)["items"]
        node = {(item["activity"], item["lifecycle"]): item["id"] for item in nodes}
        edges = get(api, "/api/v1/models/{model_id}/transitions", {}, model_id=model)["items"]
        (edge,) = (
            item["id"]
            for item in edges
            if (item["source"]["activity"], item["target"]["activity"])
            == ("Create order", "Check credit")
        )
        analytics = done(
            api,
            "/api/v1/models/{model_id}/analytics",
            path={"model_id": model},
            json={"end_activities": ["Receive payment"]},
        )
        variants = done(api, "/api/v1/datasets/{dataset_id}/variants", path={"dataset_id": dataset})
        grouping = variants["outcome_id"]
        comparison = done(
            api,
            "/api/v1/variant-groupings/{grouping_id}/comparisons",
            path={"grouping_id": grouping},
            json={"a": {}, "b": {"starts_with": ["Create order"]}},
        )
        clustering = done(
            api,
            "/api/v1/variant-groupings/{grouping_id}/clusterings",
            path={"grouping_id": grouping},
        )
        clusters = get(
            api,
            "/api/v1/variant-clusterings/{clustering_id}/clusters",
            {},
            clustering_id=clustering["outcome_id"],
        )["items"]

        document = json.dumps(ONE_STEP_MODEL)
        imported = api.call("POST", "/api/v1/reference-models", content=document)
        reference = imported.json()["id"]
        requested = api.call(
            "POST",
            "/api/v1/datasets/{dataset_id}/conformance",
            f"/api/v1/datasets/{dataset}/conformance",
            content=json.dumps({"model_id": reference}),
        ).json()["id"]
        worker = ConformancePipeline(sync_engine, ingestion_settings)
        assert worker.run(uuid.UUID(requested)) is Outcome.COMPLETED
        conformance = get(api, "/api/v1/conformance-jobs/{job_id}", {}, job_id=requested)

        analyses = OrganizationPipeline(sync_engine, ingestion_settings)
        analysis_job = api.call(
            "POST",
            "/api/v1/datasets/{dataset_id}/organization",
            f"/api/v1/datasets/{dataset}/organization",
        ).json()["id"]
        assert analyses.run(uuid.UUID(analysis_job)) is Outcome.COMPLETED
        analysed = get(api, "/api/v1/organization-jobs/{job_id}", {}, job_id=analysis_job)
        rule = api.call("POST", "/api/v1/sla-rules", content=json.dumps(PAID_IN_THIRTY_DAYS))
        rule_id = rule.json()["id"]
        evaluation_job = api.call(
            "POST",
            "/api/v1/datasets/{dataset_id}/sla",
            f"/api/v1/datasets/{dataset}/sla",
            content=json.dumps({"rule_id": rule_id}),
        ).json()["id"]
        assert analyses.run(uuid.UUID(evaluation_job)) is Outcome.COMPLETED
        evaluated = get(api, "/api/v1/organization-jobs/{job_id}", {}, job_id=evaluation_job)

        twin = get(api, "/api/v1/ingestions/{job_id}", {}, job_id=twin_job)["dataset_id"]
        case = get(api, EVENTS, {"limit": 1}, dataset_id=dataset)["items"][0]["case_id"]

    yield Seeded(
        settings=ingestion_settings,
        dataset=dataset,
        twin=twin,
        model=model,
        started_node=node["Pick goods", "start"],
        completed_node=node["Pick goods", "complete"],
        repeated_node=node["Send payment reminder", "complete"],
        edge=edge,
        discovery=discovery["id"],
        analytics_job=analytics["id"],
        analytics=analytics["result_id"],
        variant_job=variants["id"],
        grouping=grouping,
        comparison=comparison["outcome_id"],
        clustering=clustering["outcome_id"],
        representative=clusters[0]["representative"]["number"],
        reference_model=reference,
        conformance_job=requested,
        conformance=conformance["outcome_id"],
        organization_job=analysis_job,
        organization=analysed["outcome_id"],
        sla_rule=rule_id,
        evaluation=evaluated["outcome_id"],
        ingestion=twin_job,
        case=case,
    )
    discovery_queue.engine.dispose()
    analytics_queue.engine.dispose()
    variant_queue.engine.dispose()


def walk_table(s: Seeded) -> dict[str, tuple[dict[str, Any], dict[str, Any]]]:
    """One request for every ``GET`` operation: the values of its path, and its parameters.

    A new ``GET`` operation gets an entry here, or the walk fails.
    """
    model = {"model_id": s.model}
    node = {**model, "node_id": s.completed_node}
    edge = {**model, "edge_id": s.edge}
    result = {"result_id": s.analytics}
    result_node = {**result, "node_id": s.completed_node}
    repeated = {**result, "node_id": s.repeated_node}
    result_edge = {**result, "edge_id": s.edge}
    grouping = {"grouping_id": s.grouping}
    variant: dict[str, Any] = {**grouping, "number": 1}
    comparison = {"comparison_id": s.comparison}
    clustering = {"clustering_id": s.clustering}
    checked = {"result_id": s.conformance}
    form: dict[str, Any] = {**checked, "number": 1}
    handled = {"result_id": s.organization}
    evaluated = {"result_id": s.evaluation}
    every = {"limit": 500}
    analysis = "/api/v1/organization-results/{result_id}"
    groupings = "/api/v1/variant-groupings/{grouping_id}"
    compared = "/api/v1/variant-comparisons/{comparison_id}"
    clustered = "/api/v1/variant-clusterings/{clustering_id}"
    conformance = "/api/v1/conformance-results/{result_id}"
    return {
        "/api/v1/presentation": ({}, {}),
        "/api/v1/datasets": ({}, {}),
        "/api/v1/datasets/{dataset_id}": ({"dataset_id": s.dataset}, {}),
        EVENTS: ({"dataset_id": s.dataset}, every),
        "/api/v1/ingestions": ({}, {}),
        "/api/v1/ingestions/{job_id}": ({"job_id": s.ingestion}, {}),
        "/api/v1/ingestions/{job_id}/report": ({"job_id": s.ingestion}, {}),
        "/api/v1/ingestions/{job_id}/rejections": ({"job_id": s.ingestion}, {}),
        "/api/v1/discoveries/{job_id}": ({"job_id": s.discovery}, {}),
        "/api/v1/datasets/{dataset_id}/models": ({"dataset_id": s.dataset}, {}),
        "/api/v1/models/{model_id}": (model, {}),
        "/api/v1/models/{model_id}/graph": (model, {}),
        "/api/v1/models/{model_id}/activities": (model, every),
        "/api/v1/models/{model_id}/transitions": (model, every),
        "/api/v1/models/{model_id}/activities/{node_id}": (node, {}),
        "/api/v1/models/{model_id}/transitions/{edge_id}": (edge, {}),
        "/api/v1/models/{model_id}/activities/{node_id}/cases": (node, every),
        ACTIVITY_EVENTS: (node, every),
        "/api/v1/models/{model_id}/transitions/{edge_id}/cases": (edge, every),
        TRANSITION_PAIRS: (edge, every),
        "/api/v1/models/{model_id}/analytics": (model, {}),
        "/api/v1/analytics-jobs/{job_id}": ({"job_id": s.analytics_job}, {}),
        "/api/v1/analytics/{result_id}": (result, {}),
        "/api/v1/analytics/{result_id}/transitions": (result, every),
        "/api/v1/analytics/{result_id}/transitions/{edge_id}": (result_edge, {}),
        "/api/v1/analytics/{result_id}/activities": (result, every),
        "/api/v1/analytics/{result_id}/activities/{node_id}": (result_node, {}),
        "/api/v1/analytics/{result_id}/bottlenecks": (result, {}),
        "/api/v1/analytics/{result_id}/overlay": (result, {}),
        "/api/v1/analytics/{result_id}/cases": (result, every),
        EXECUTIONS: (result_node, every),
        "/api/v1/analytics/{result_id}/activities/{node_id}/rework": (repeated, every),
        ELAPSED_PAIRS: (result_edge, every),
        "/api/v1/datasets/{dataset_id}/variants": ({"dataset_id": s.dataset}, {}),
        "/api/v1/variant-jobs/{job_id}": ({"job_id": s.variant_job}, {}),
        groupings: (grouping, {}),
        f"{groupings}/activities": (grouping, {}),
        f"{groupings}/variants": (grouping, {}),
        f"{groupings}/variants/{{number}}": (variant, {}),
        f"{groupings}/variants/{{number}}/steps": (variant, {}),
        f"{groupings}/variants/{{number}}/difference": (variant, {"from": 2}),
        f"{groupings}/cases": (grouping, every),
        f"{groupings}/comparisons": (grouping, {}),
        compared: (comparison, {}),
        f"{compared}/variants": (comparison, {}),
        f"{compared}/cases": (comparison, {"side": "a"}),
        f"{groupings}/clusterings": (grouping, {}),
        clustered: (clustering, {}),
        f"{clustered}/clusters": (clustering, {}),
        f"{clustered}/members": (clustering, {"representative": s.representative}),
        f"{clustered}/excluded": (clustering, {"reason": "too_rare"}),
        "/api/v1/reference-models": ({}, {}),
        "/api/v1/reference-models/{model_id}": ({"model_id": s.reference_model}, {}),
        "/api/v1/reference-models/{model_id}/conformance": ({"model_id": s.reference_model}, {}),
        "/api/v1/datasets/{dataset_id}/conformance": ({"dataset_id": s.dataset}, {}),
        "/api/v1/conformance-jobs/{job_id}": ({"job_id": s.conformance_job}, {}),
        conformance: (checked, {}),
        f"{conformance}/activities": (checked, {}),
        f"{conformance}/forms": (checked, {}),
        f"{conformance}/forms/{{number}}": (form, {}),
        f"{conformance}/forms/{{number}}/steps": (form, {}),
        f"{conformance}/forms/{{number}}/alignment": (form, {}),
        f"{conformance}/cases": (checked, every),
        f"{conformance}/deviations": (checked, {"case_id": s.case}),
        "/api/v1/datasets/{dataset_id}/organization": ({"dataset_id": s.dataset}, {}),
        "/api/v1/organization-jobs/{job_id}": ({"job_id": s.organization_job}, {}),
        analysis: (handled, {}),
        f"{analysis}/resources": (handled, every),
        f"{analysis}/pairs": (handled, {}),
        f"{analysis}/cases": (handled, every),
        f"{analysis}/handovers": (handled, {"case_id": s.case}),
        "/api/v1/sla-rules": ({}, {}),
        "/api/v1/sla-rules/{rule_id}": ({"rule_id": s.sla_rule}, {}),
        "/api/v1/datasets/{dataset_id}/sla": ({"dataset_id": s.dataset}, {}),
        "/api/v1/sla-results/{result_id}": (evaluated, {}),
        "/api/v1/sla-results/{result_id}/cases": (evaluated, every),
    }


def recorded_names() -> set[str]:
    """The resource names of the log, read from the file and not from Pulse."""
    with (LOG / "events.csv").open(newline="") as source:
        return {row["resource"] for row in csv.DictReader(source) if row["resource"]}


def texts(value: Any) -> Iterator[str]:
    """Every text value of a JSON answer."""
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for item in value.values():
            yield from texts(item)
    elif isinstance(value, list):
        for item in value:
            yield from texts(item)


def has_content(answer: Any) -> bool:
    """A page or a list has rows, and any other answer has members."""
    if isinstance(answer, dict) and "items" in answer:
        return bool(answer["items"])
    return bool(answer)


def walk(api: ContractClient, seeded: Seeded) -> set[str]:
    """Every ``GET`` operation of the contract under ``/api/v1``, read once and answered with
    content; those whose answer holds a recorded resource name as a whole text value."""
    operations = {
        path
        for path, methods in api.document["paths"].items()
        if path.startswith("/api/v1/") and "get" in methods
    }
    table = walk_table(seeded)
    assert not operations - set(table), "a GET operation has no entry in the walk"
    assert not set(table) - operations, "the walk names an operation that does not exist"
    names = recorded_names()
    assert names
    found = set()
    for template, (path, params) in table.items():
        answer = get(api, template, params, **path)
        assert has_content(answer), f"{template} answered with nothing to look through"
        if names & set(texts(answer)):
            found.add(template)
    return found


def test_no_read_holds_a_resource_name_when_names_are_pseudonymised(
    seeded: Seeded, capsys: pytest.CaptureFixture[str]
) -> None:
    """Every ``GET`` operation, with the setting off and on; and no line logged while the API
    starts and answers with it on holds the key or a recorded name.

    What this does not show (ADR-0048): it compares whole text values, so a name inside a
    longer text, such as an attribute or an activity that quotes it, passes. It does not read
    the names of members, the bodies of errors, or the answers of ``POST`` and ``DELETE``
    operations. It sends one request per operation, with one set of parameters, against
    synthetic data in which no attribute, activity or case ID equals a resource name.
    """
    with reading(seeded.settings) as api:
        assert walk(api, seeded) == CARRY_RESOURCES | ORGANIZATION_LISTS

    capsys.readouterr()
    with reading(seeded.pseudonymised()) as api:
        assert walk(api, seeded) == set()
    output = capsys.readouterr()
    logged = output.out + output.err

    assert logged.count("http.request") >= len(walk_table(seeded))
    assert KEY not in logged
    assert {name for name in recorded_names() if name in logged} == set()


def events_of(api: ContractClient, dataset: str) -> list[dict[str, Any]]:
    events: list[dict[str, Any]] = []
    params: dict[str, Any] = {"limit": 500}
    while True:
        page = get(api, EVENTS, params, dataset_id=dataset)
        events.extend(page["items"])
        if page["next_cursor"] is None:
            return events
        params["cursor"] = page["next_cursor"]


def labels_beside_the_events_list(api: ContractClient, s: Seeded) -> dict[str, list[Any]]:
    """By operation, the event ID and label of every resource that the other four send."""
    every = {"limit": 500}
    found: dict[str, list[Any]] = {name: [] for name in CARRY_RESOURCES - {EVENTS}}
    for node in (s.started_node, s.completed_node):
        page = get(api, ACTIVITY_EVENTS, every, model_id=s.model, node_id=node)
        found[ACTIVITY_EVENTS] += [(e["event_id"], e["resource"]) for e in page["items"]]
    page = get(api, EXECUTIONS, every, result_id=s.analytics, node_id=s.completed_node)
    found[EXECUTIONS] += [
        (ref["event_id"], ref["resource"])
        for item in page["items"]
        for ref in (item["start"], item["complete"])
        if ref is not None
    ]
    for template, path in (
        (TRANSITION_PAIRS, {"model_id": s.model}),
        (ELAPSED_PAIRS, {"result_id": s.analytics}),
    ):
        page = get(api, template, every, edge_id=s.edge, **path)
        found[template] += [
            (event["event_id"], event["resource"])
            for pair in page["items"]
            for event in (pair["source"], pair["target"])
        ]
    return found


def test_one_resource_has_one_code_in_a_dataset_and_another_in_the_next(seeded: Seeded) -> None:
    with reading(seeded.settings) as api:
        recorded = events_of(api, seeded.dataset)
    with reading(seeded.pseudonymised()) as api:
        listed = events_of(api, seeded.dataset)
        twin = events_of(api, seeded.twin)
        elsewhere = labels_beside_the_events_list(api, seeded)

    label_of = {event["event_id"]: event["resource"] for event in listed}
    code_of: dict[str, str] = {}
    for event in recorded:
        name, code = event["resource"], label_of[event["event_id"]]
        if name is None:
            assert code is None
        else:
            assert code != name
            assert code_of.setdefault(name, code) == code
    assert set(code_of) == recorded_names()
    assert len(set(code_of.values())) == len(code_of)

    for operation, labels in elsewhere.items():
        assert any(code is not None for _, code in labels), operation
        for event_id, code in labels:
            assert code == label_of[event_id], operation

    # The same events again: the same names at the same records, under other codes.
    name_at = {event["source_sequence"]: event["resource"] for event in recorded}
    twin_code_of = {
        name_at[event["source_sequence"]]: event["resource"]
        for event in twin
        if event["resource"] is not None
    }
    assert set(twin_code_of) == set(code_of)
    assert set(twin_code_of.values()).isdisjoint(code_of.values())
