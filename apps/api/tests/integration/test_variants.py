"""The variant grouping against real PostgreSQL: requests, results, provenance, identity,
concurrency, fencing, deletion, constraints, limits and the contract (ADR-0039, ADR-0040).

Expected values come from the hand-calculated fixtures in ``datasets/synthetic/variant-fixtures``
(and from the rows written out by hand below), never from the program's own output.
"""

import asyncio
import base64
import csv
import json
import threading
import time
import uuid
from collections import Counter
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import polars as pl
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, func, select, text, update
from sqlalchemy.exc import DBAPIError, IntegrityError, OperationalError
from sqlalchemy.orm import Session
from test_discovery import (  # noqa: F401  # fixtures and helpers shared with discovery
    MAPPING,
    SYNTHETIC,
    RecordingQueue,
    import_dataset,
)
from test_ingestion_api import ContractClient

from pulse.config import Mode, Settings
from pulse.database import create_engine as create_async_engine
from pulse.database import create_sessionmaker, create_sync_engine
from pulse.leasing import Outcome
from pulse.main import create_app
from pulse.modules.event_logs.service import read_trace_events
from pulse.modules.variants import pipeline as variants_pipeline
from pulse.modules.variants import service, tasks
from pulse.modules.variants.api import get_variants_queue
from pulse.modules.variants.engine import ALGORITHM_VERSION, Grouping, canonical_json, group
from pulse.modules.variants.engine import clustering as clustering_engine
from pulse.modules.variants.engine import comparison as comparison_engine
from pulse.modules.variants.engine.distance import difference as engine_difference
from pulse.modules.variants.engine.filters import CaseFilter
from pulse.modules.variants.identity import GROUPING_NAMESPACE, grouping_cache_key, grouping_id_for
from pulse.modules.variants.jobs import JOBS, claim
from pulse.modules.variants.models import (
    Variant,
    VariantActivity,
    VariantCase,
    VariantClustering,
    VariantClusterMember,
    VariantComparison,
    VariantComparisonItem,
    VariantGrouping,
    VariantJob,
    VariantKind,
    VariantStatus,
)
from pulse.modules.variants.pipeline import (
    ClusteringComputation,
    ComparisonComputation,
    GroupingComputation,
    VariantPipeline,
)
from pulse.modules.variants.schemas import utc
from pulse.pagination import cursor_scope, encode_cursor

pytestmark = pytest.mark.integration

REPOSITORY = Path(__file__).resolve().parents[4]
FIXTURES = SYNTHETIC / "variant-fixtures"
RECORDED = REPOSITORY / "apps" / "web" / "src" / "test" / "variants"
WRITTEN_HERE = REPOSITORY / "dist" / "variant-responses"
LIFECYCLE_MAPPING = {**MAPPING, "resource": "resource"}

DATASET_VARIANTS = "/api/v1/datasets/{dataset_id}/variants"
JOB = "/api/v1/variant-jobs/{job_id}"
GROUPING = "/api/v1/variant-groupings/{grouping_id}"
ACTIVITIES = GROUPING + "/activities"
RANKING = GROUPING + "/variants"
ONE_VARIANT = GROUPING + "/variants/{number}"
STEPS = ONE_VARIANT + "/steps"
CASES = GROUPING + "/cases"
COMPARISONS = GROUPING + "/comparisons"
COMPARISON = "/api/v1/variant-comparisons/{comparison_id}"
ITEMS = COMPARISON + "/variants"
COMPARED_CASES = COMPARISON + "/cases"


class InlineVariantQueue:
    """Runs the variant job immediately, in-process, as a worker would."""

    def __init__(self, settings: Settings) -> None:
        self.engine = create_sync_engine(settings)
        self.settings = settings
        self.sent: list[uuid.UUID] = []

    def enqueue(self, job_id: uuid.UUID) -> None:
        self.sent.append(job_id)
        VariantPipeline(self.engine, self.settings).run(job_id)


@pytest.fixture
def variant_queue(ingestion_settings: Settings) -> Iterator[InlineVariantQueue]:
    inline = InlineVariantQueue(ingestion_settings)
    yield inline
    inline.engine.dispose()


@pytest.fixture
def api(
    ingestion_settings: Settings, variant_queue: InlineVariantQueue
) -> Iterator[ContractClient]:
    app = create_app(ingestion_settings)
    app.dependency_overrides[get_variants_queue] = lambda: variant_queue
    with TestClient(app) as client:
        yield ContractClient(client)


@pytest.fixture
def waiting_api(ingestion_settings: Settings) -> Iterator[ContractClient]:
    """An API whose jobs stay pending: nothing runs them."""
    app = create_app(ingestion_settings)
    app.dependency_overrides[get_variants_queue] = RecordingQueue
    with TestClient(app) as client:
        yield ContractClient(client)


def get(api: ContractClient, template: str, **values: Any) -> Any:
    params = {k: v for k, v in values.pop("params", {}).items() if v is not None}
    response = api.call("GET", template, template.format(**values), params=params)
    assert response.status_code == 200, response.text
    return response.json()


def refused(api: ContractClient, template: str, status: int, **values: Any) -> Any:
    params = values.pop("params", {})
    response = api.call("GET", template, template.format(**values), params=params)
    assert response.status_code == status, response.text
    return response.json()


def pages(api: ContractClient, template: str, **values: Any) -> list[Any]:
    """Every item of a paginated list, following its cursors."""
    params = dict(values.pop("params", {}))
    items: list[Any] = []
    while True:
        page = get(api, template, params=params, **values)
        items.extend(page["items"])
        if page["next_cursor"] is None:
            return items
        params["cursor"] = page["next_cursor"]


def request(api: ContractClient, dataset: uuid.UUID) -> Any:
    return api.call("POST", DATASET_VARIANTS, DATASET_VARIANTS.format(dataset_id=dataset))


def grouped(api: ContractClient, dataset: uuid.UUID) -> str:
    """The ID of a dataset's grouping, requested and computed."""
    response = request(api, dataset)
    assert response.status_code in (200, 202), response.text
    job = response.json()
    assert job["status"] == "completed", job
    return str(job["outcome_id"])


def import_fixture(
    import_dataset: Callable[..., uuid.UUID],  # noqa: F811
    name: str,
    mapping: dict[str, Any] | None = None,
) -> uuid.UUID:
    return import_dataset(FIXTURES / name / "events.csv", name, mapping)


def byte_sorted(names: list[str]) -> list[str]:
    return sorted(names, key=str.encode)


def instant(moment: str) -> datetime:
    return datetime.fromisoformat(moment).replace(tzinfo=UTC)


# --- every count equals its list ----------------------------------------------------------


def reconcile_variant(
    api: ContractClient,
    grouping_id: str,
    item: dict[str, Any],
    activities: list[dict[str, Any]],
    selected: int,
    page: int,
) -> list[dict[str, Any]]:
    """One row of the ranking against its cases, its order-dependent cases, its steps and its
    own page. Returns its cases."""
    number = item["variant"]["number"]
    listed = pages(api, CASES, grouping_id=grouping_id, params={"variant": number, "limit": page})
    assert len(listed) == item["cases"] == item["variant"]["cases"]
    ids = [case["case_id"] for case in listed]
    assert ids == byte_sorted(ids)
    assert {case["variant_number"] for case in listed} == {number}
    dependent = pages(
        api,
        CASES,
        grouping_id=grouping_id,
        params={"variant": number, "order_dependent": True, "limit": page},
    )
    assert len(dependent) == item["order_dependent_cases"]
    assert [c["case_id"] for c in dependent] == [
        c["case_id"] for c in listed if c["order_dependent"]
    ]
    steps = pages(api, STEPS, grouping_id=grouping_id, number=number, params={"limit": page})
    assert [s["number"] for s in steps] == list(range(1, item["variant"]["step_count"] + 1))
    assert item["variant"]["first_steps"] == [s["activity"] for s in steps][:30]
    detail = get(api, ONE_VARIANT, grouping_id=grouping_id, number=number)
    fields = ("number", "position", "cases", "step_count")
    assert {k: detail[k] for k in fields} == {k: item["variant"][k] for k in fields}
    assert (detail["rank"], detail["tied"]) == (item["rank"], item["tied"])
    assert detail["order_dependent_cases"] == item["order_dependent_cases"]
    assert detail["cases_with_steps"] == selected
    counted = Counter(s["activity"] for s in steps)
    activity_number = {a["activity"]: a["number"] for a in activities}
    assert detail["repeated"] == [
        {"activity": name, "times": times}
        for name, times in sorted(counted.items(), key=lambda kv: activity_number[kv[0]])
        if times > 1
    ]
    return listed


def reconcile(api: ContractClient, grouping_id: str, page: int = 2) -> dict[str, Any]:
    """Every number of a grouping against the list behind it, over every page of ``page`` rows.

    Returns what it read, so that a test can compare it with what was worked out by hand.
    """
    grouping = get(api, GROUPING, grouping_id=grouping_id)
    activities = pages(api, ACTIVITIES, grouping_id=grouping_id, params={"limit": page})
    assert [a["number"] for a in activities] == list(range(1, grouping["activities"] + 1))
    names = [a["activity"] for a in activities]
    assert names == byte_sorted(names)
    assert len(set(names)) == len(names)
    assert sum(a["steps"] for a in activities) == grouping["steps"]
    other = {item["lifecycle"]: item["events"] for item in grouping["other_events"]}
    assert sum(a["other_events"] for a in activities) == sum(other.values())
    assert grouping["events"] == grouping["steps"] + sum(other.values())
    assert [i["lifecycle"] for i in grouping["other_events"]] == byte_sorted(list(other))
    assert sum(1 for a in activities if a["steps"] == 0) == grouping["activities_never_completed"]

    ranking = pages(api, RANKING, grouping_id=grouping_id, params={"limit": page})
    first_page = get(api, RANKING, grouping_id=grouping_id)
    assert [item["position"] for item in ranking] == list(range(1, grouping["variants"] + 1))
    assert sum(item["cases"] for item in ranking) == grouping["cases_with_steps"]
    assert (
        sum(item["order_dependent_cases"] for item in ranking) == grouping["order_dependent_cases"]
    )
    selected = grouping["cases_with_steps"]
    assert first_page["totals"] == {
        "selected": selected,
        "borderline": 0,
        "without_steps": grouping["cases"] - selected,
        "out": 0,
        "order_dependent": grouping["order_dependent_cases"],
    }
    assert first_page["variants"] == grouping["variants"]
    assert first_page["filter"] == {
        "period": None,
        "starts_with": None,
        "ends_with": None,
        "version": 1,
    }
    covered, needed = 0, 0
    for item in ranking:  # the fewest variants from the top that hold 80%, in whole numbers
        covered += item["cases"]
        needed += 1
        if covered * 100 >= selected * 80:
            break
    assert first_page["variants_for_80_percent"] == (needed if selected else 0)

    members: dict[int, list[dict[str, Any]]] = {
        item["variant"]["number"]: reconcile_variant(
            api, grouping_id, item, activities, selected, page
        )
        for item in ranking
    }

    everything = pages(api, CASES, grouping_id=grouping_id, params={"limit": page * 3 + 1})
    ids = [case["case_id"] for case in everything]
    assert len(everything) == grouping["cases"]
    assert ids == byte_sorted(ids)
    assert len(set(ids)) == len(ids)
    without = pages(api, CASES, grouping_id=grouping_id, params={"without_steps": True})
    assert len(without) == grouping["cases"] - selected
    assert {case["variant_number"] for case in without} <= {None}
    # Every case is in exactly one list: a variant's, or the cases without a step.
    in_a_list = [c["case_id"] for c in without]
    in_a_list += [c["case_id"] for listed in members.values() for c in listed]
    assert sorted(in_a_list) == sorted(ids)
    with_other = pages(api, CASES, grouping_id=grouping_id, params={"with_other_events": True})
    assert len(with_other) == grouping["cases_with_other_events"]
    assert sum(case["other_events"] for case in everything) == sum(other.values())
    dependent = pages(api, CASES, grouping_id=grouping_id, params={"order_dependent": True})
    assert len(dependent) == grouping["order_dependent_cases"]
    return {
        "grouping": grouping,
        "activities": activities,
        "ranking": ranking,
        "cases": everything,
        "without_steps": without,
    }


# --- requests, results and the contract ---------------------------------------------------


def test_a_grouping_is_requested_computed_stored_and_served(
    api: ContractClient,
    import_dataset: Callable[..., uuid.UUID],  # noqa: F811
    variant_queue: InlineVariantQueue,
) -> None:
    dataset = import_fixture(import_dataset, "ranking-and-ties")
    first = request(api, dataset)

    assert first.status_code == 202
    job = first.json()
    assert first.headers["location"] == f"/api/v1/variant-jobs/{job['id']}"
    assert job["status"] == "completed"
    assert (job["kind"], job["dataset_id"], job["grouping_id"], job["input"]) == (
        "grouping",
        str(dataset),
        None,
        None,
    )
    assert (job["algorithm"], job["algorithm_version"], job["attempts"]) == (
        "variant-grouping",
        ALGORITHM_VERSION,
        1,
    )
    assert job["error"] is None
    assert set(job["timings"]) == {
        "retrieval_ms",
        "computation_ms",
        "verification_ms",
        "serialization_ms",
        "persistence_ms",
        "end_to_end_ms",
    }
    grouping_id = job["outcome_id"]

    # The same request again: the stored result, answered with 200 and not computed twice.
    again = request(api, dataset)
    assert again.status_code == 200
    assert again.json()["id"] == job["id"]
    assert again.json()["outcome_id"] == grouping_id
    assert again.headers["location"] == first.headers["location"]
    assert variant_queue.sent == [uuid.UUID(job["id"])]

    assert get(api, JOB, job_id=job["id"]) == job
    listed = get(api, DATASET_VARIANTS, dataset_id=dataset)
    assert [g["id"] for g in listed["items"]] == [grouping_id]
    assert listed["next_cursor"] is None

    grouping = get(api, GROUPING, grouping_id=grouping_id)
    assert {k: grouping[k] for k in listed["items"][0]} == listed["items"][0]
    assert grouping["algorithm"] == "variant-grouping"
    assert grouping["config"] == {"step_rule": "completed", "same_instant": "source_order"}
    assert (grouping["current"], grouping["schema_version"]) == (True, 1)
    assert set(grouping["library_versions"]) == {"pulse", "python", "polars"}
    assert len(grouping["checksum"]) == 64
    assert len(grouping["dataset_fingerprint"]) == 64
    # Worked out by hand from events.csv: 19 events, 10 cases, six sequences, six activities.
    assert (grouping["events"], grouping["steps"], grouping["cases"]) == (19, 19, 10)
    assert (grouping["variants"], grouping["activities"], grouping["cases_with_steps"]) == (
        6,
        6,
        10,
    )
    assert grouping["other_events"] == []
    assert (grouping["order_dependent_cases"], grouping["activities_never_completed"]) == (0, 0)

    ranking = get(api, RANKING, grouping_id=grouping_id)
    assert [(i["position"], i["rank"], i["tied"], i["cases"]) for i in ranking["items"]] == [
        (1, 1, False, 3),  # A C
        (2, 2, True, 2),  # A B
        (3, 2, True, 2),  # A B C
        (4, 4, True, 1),  # Z
        (5, 4, True, 1),  # a
        (6, 4, True, 1),  # Ä
    ]
    assert [i["variant"]["first_steps"] for i in ranking["items"]] == [
        ["A", "C"],
        ["A", "B"],
        ["A", "B", "C"],
        ["Z"],
        ["a"],
        ["Ä"],
    ]
    # Variants, in numbers: the order of all sequences, whatever their counts.
    assert [i["variant"]["number"] for i in ranking["items"]] == [3, 1, 2, 4, 5, 6]
    assert ranking["variants_for_80_percent"] == 4  # 3, 5, 7, 8 of 10 cases: 8 * 100 >= 10 * 80
    assert ranking["next_cursor"] is None
    reconcile(api, grouping_id)


EXPECTED = sorted(path.parent.name for path in FIXTURES.glob("*/expected.json"))
WITH_GROUPING = [
    name
    for name in EXPECTED
    if "grouping" in json.loads((FIXTURES / name / "expected.json").read_text())
]


def test_every_fixture_that_states_a_grouping_is_served() -> None:
    assert WITH_GROUPING == [
        "comparisons",
        "one-order-one-form",
        "ranking-and-ties",
        "rework",
        "same-instant",
        "steps-and-lifecycle",
    ]


@pytest.mark.parametrize("name", WITH_GROUPING)
def test_the_fixtures_are_served_as_they_were_worked_out_by_hand(
    api: ContractClient,
    import_dataset: Callable[..., uuid.UUID],  # noqa: F811
    name: str,
) -> None:
    expected = json.loads((FIXTURES / name / "expected.json").read_text())["grouping"]
    seen = reconcile(api, grouped(api, import_fixture(import_dataset, name)))
    grouping = seen["grouping"]

    assert grouping["events"] == expected["events"]
    assert grouping["steps"] == expected["steps"]
    assert {i["lifecycle"]: i["events"] for i in grouping["other_events"]} == expected[
        "other_events"
    ]
    assert grouping["cases"] == expected["cases"]
    assert grouping["cases_with_steps"] == expected["cases_with_steps"]
    assert grouping["cases_with_other_events"] == expected["cases_with_other_events"]
    assert grouping["order_dependent_cases"] == expected["order_dependent"]
    assert [a["activity"] for a in seen["activities"]] == expected["activities"]
    never = [a["activity"] for a in seen["activities"] if a["steps"] == 0]
    assert never == expected["never_a_step"]
    assert [c["case_id"] for c in seen["without_steps"]] == expected.get("without_steps", [])

    for want in expected["variants"]:
        row = next(i for i in seen["ranking"] if i["variant"]["number"] == want["number"])
        steps = pages(
            api,
            STEPS,
            grouping_id=grouping["id"],
            number=want["number"],
            params={"limit": 2},
        )
        assert [s["activity"] for s in steps] == want["steps"]
        assert (row["position"], row["rank"], row["tied"]) == (
            want["position"],
            want["rank"],
            want["tied"],
        )
        assert row["order_dependent_cases"] == want["order_dependent"]
        listed = [c["case_id"] for c in seen["cases"] if c["variant_number"] == want["number"]]
        assert listed == byte_sorted(want["cases"])
        assert row["variant"]["first_steps"] == want["steps"][:30]
        assert row["variant"]["step_count"] == len(want["steps"])


def test_the_same_log_in_three_formats_gives_one_checksum(
    api: ContractClient,
    import_dataset: Callable[..., uuid.UUID],  # noqa: F811
) -> None:
    """AC-3. The checksum of itsm-tiny was computed by hand, with the standard library, before
    the engine first ran (``test_variants_grouping.py``)."""
    pinned = "e651d27cc021cfe6034d409c99cba40b0ab326335a247a82773de9cbc778cf9f"
    xes = {
        "case_id": "case:concept:name",
        "activity": "concept:name",
        "timestamp": "time:timestamp",
        "lifecycle": "lifecycle:transition",
    }
    found = {}
    for fmt in ("csv", "json", "xes"):
        dataset = import_dataset(
            SYNTHETIC / "itsm-tiny" / f"events.{fmt}",
            f"tiny-{fmt}",
            xes if fmt == "xes" else MAPPING,
        )
        found[fmt] = get(api, GROUPING, grouping_id=grouped(api, dataset))
    assert {g["checksum"] for g in found.values()} == {pinned}
    assert len({g["id"] for g in found.values()}) == 3  # three datasets, three groupings
    assert len({g["dataset_fingerprint"] for g in found.values()}) == 3

    manifest = json.loads((SYNTHETIC / "o2c-small" / "manifest.json").read_text())
    checksums = set()
    for fmt in ("csv", "json", "xes"):
        mapping = manifest["mapping"]["xes" if fmt == "xes" else "csv_json"]
        mapping = {k: v for k, v in mapping.items() if k != "attributes"}
        dataset = import_dataset(SYNTHETIC / "o2c-small" / f"events.{fmt}", f"o2c-{fmt}", mapping)
        checksums.add(get(api, GROUPING, grouping_id=grouped(api, dataset))["checksum"])
    assert len(checksums) == 1


def test_every_count_equals_its_list_on_a_larger_log(
    api: ContractClient,
    import_dataset: Callable[..., uuid.UUID],  # noqa: F811
) -> None:
    dataset = import_dataset(SYNTHETIC / "itsm-small" / "events.csv", "itsm", LIFECYCLE_MAPPING)

    seen = reconcile(api, grouped(api, dataset), page=40)

    assert seen["grouping"]["cases"] == 100
    assert seen["grouping"]["variants"] > 3
    assert len(seen["ranking"]) == seen["grouping"]["variants"]


# What a wrong start, a wrong end or a wrong variant of equal length would show: the invariants
# cannot see them, so these are worked out by hand from events.csv.
ITSM_TINY_CASES = {
    # case: (variant number, start, end, order-dependent)
    "INC-1": (2, "2026-03-02T09:00", "2026-03-03T11:00", True),
    "INC-2": (1, "2026-03-02T09:30", "2026-03-03T13:00", False),
    "INC-3": (3, "2026-03-02T10:00", "2026-03-03T17:30", False),
    "INC-4": (2, "2026-03-02T10:30", "2026-03-03T12:30", False),
}
FILTERS_CASES = {
    # F3 starts with an event that is not a step, a microsecond before the day begins; F6 has
    # no step at all, and one event that is not a step.
    "F1": (1, "2026-03-02T00:00", "2026-03-02T05:00", False, 0),
    "F2": (1, "2026-03-03T00:00", "2026-03-03T05:00", False, 0),
    "F3": (1, "2026-03-01T23:59:59.999999", "2026-03-02T02:00", False, 1),
    "F4": (1, "2026-03-02T09:00", "2026-03-05T09:00", False, 0),
    "F5": (2, "2026-03-02T10:00", "2026-03-02T13:00", True, 0),
    "F6": (None, "2026-03-02T11:00", "2026-03-02T11:00", False, 1),
    "F7": (1, "2026-03-02T23:30", "2026-03-03T01:00", False, 0),
}


def test_case_starts_ends_and_variants_are_the_ones_worked_out_by_hand(
    api: ContractClient,
    import_dataset: Callable[..., uuid.UUID],  # noqa: F811
) -> None:
    tiny = grouped(api, import_dataset(SYNTHETIC / "itsm-tiny" / "events.csv", "tiny", MAPPING))
    served = {c["case_id"]: c for c in pages(api, CASES, grouping_id=tiny)}
    assert {
        case: (
            row["variant_number"],
            datetime.fromisoformat(row["started_at"]),
            datetime.fromisoformat(row["ended_at"]),
            row["order_dependent"],
        )
        for case, row in served.items()
    } == {
        case: (number, instant(start), instant(end), dependent)
        for case, (number, start, end, dependent) in ITSM_TINY_CASES.items()
    }
    # INC-1 and INC-4 differ by what their instants hold, not by their length: one variant.
    assert [served[c]["variant_number"] for c in ("INC-1", "INC-4")] == [2, 2]
    assert served["INC-2"]["variant_number"] != served["INC-3"]["variant_number"]

    filters = grouped(api, import_fixture(import_dataset, "filters"))
    served = {c["case_id"]: c for c in pages(api, CASES, grouping_id=filters)}
    assert {
        case: (
            row["variant_number"],
            datetime.fromisoformat(row["started_at"]),
            datetime.fromisoformat(row["ended_at"]),
            row["order_dependent"],
            row["other_events"],
        )
        for case, row in served.items()
    } == {
        case: (number, instant(start), instant(end), dependent, other)
        for case, (number, start, end, dependent, other) in FILTERS_CASES.items()
    }
    assert get(api, GROUPING, grouping_id=filters)["checksum"] == (
        "d05866f2fa8599a4657734bd10ee9c5916d53ae8a1bb3cd06b70db374596c2d6"
    )


def test_a_variant_that_repeats_activities_says_which(
    api: ContractClient,
    import_dataset: Callable[..., uuid.UUID],  # noqa: F811
) -> None:
    grouping_id = grouped(api, import_fixture(import_dataset, "rework"))

    seen = reconcile(api, grouping_id)

    repeating = [
        get(api, ONE_VARIANT, grouping_id=grouping_id, number=i["variant"]["number"])
        for i in seen["ranking"]
    ]
    assert any(detail["repeated"] for detail in repeating)
    assert all(r["times"] >= 2 for detail in repeating for r in detail["repeated"])


def test_older_versions_are_listed_newest_first_and_are_not_current(
    api: ContractClient,
    import_dataset: Callable[..., uuid.UUID],  # noqa: F811
    sync_engine: Engine,
) -> None:
    dataset = import_fixture(import_dataset, "ranking-and-ties")
    current = grouped(api, dataset)
    older = [str(uuid.uuid4()) for _ in range(2)]
    with sync_engine.begin() as connection:
        for position, found in enumerate(older):
            connection.execute(
                text(
                    """
                    INSERT INTO variant_grouping (id, dataset_id, cache_key, dataset_fingerprint,
                        checksum, algorithm, algorithm_version, schema_version, config, events,
                        steps, other_events, cases, cases_with_steps, cases_with_other_events,
                        order_dependent_cases, variants, activities, library_versions, created_at)
                    SELECT :id, dataset_id, :key, dataset_fingerprint, checksum, algorithm,
                        '0.9.0', schema_version, config, events, steps, other_events, cases,
                        cases_with_steps, cases_with_other_events, order_dependent_cases, variants,
                        activities, library_versions, created_at - interval '1 day'
                    FROM variant_grouping WHERE id = :current
                    """
                ),
                {"id": found, "key": f"{position}" * 64, "current": current},
            )
    # Two older ones share one instant: the ID breaks the tie, so the order is total.
    ordered = [current, *sorted(older)]
    listed = pages(api, DATASET_VARIANTS, dataset_id=dataset, params={"limit": 1})
    assert [g["id"] for g in listed] == ordered
    assert [g["current"] for g in listed] == [True, False, False]
    assert [g["algorithm_version"] for g in listed] == [ALGORITHM_VERSION, "0.9.0", "0.9.0"]
    assert get(api, GROUPING, grouping_id=older[0])["current"] is False
    assert reconcile(api, current)["grouping"]["current"] is True


def test_the_library_versions_are_stored_and_are_not_in_the_key_or_the_checksum(
    api: ContractClient,
    import_dataset: Callable[..., uuid.UUID],  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    csv = import_dataset(SYNTHETIC / "itsm-tiny" / "events.csv", "csv", MAPPING)
    first = get(api, GROUPING, grouping_id=grouped(api, csv))
    monkeypatch.setattr(
        variants_pipeline, "library_versions", lambda: {"pulse": "9", "python": "9", "polars": "9"}
    )
    json_log = import_dataset(SYNTHETIC / "itsm-tiny" / "events.json", "json", MAPPING)
    second = get(api, GROUPING, grouping_id=grouped(api, json_log))

    assert first["library_versions"] != second["library_versions"]
    assert second["library_versions"] == {"pulse": "9", "python": "9", "polars": "9"}
    assert first["checksum"] == second["checksum"]


def test_the_result_is_named_by_its_inputs() -> None:
    key = grouping_cache_key("a" * 64)

    assert len(key) == 64
    assert key != grouping_cache_key("b" * 64)  # another dataset
    assert key != grouping_cache_key("a" * 64, algorithm_version="0.9.0")  # another algorithm
    assert grouping_id_for(key) == uuid.uuid5(GROUPING_NAMESPACE, key)
    assert grouping_id_for(key) != grouping_id_for(grouping_cache_key("b" * 64))


def test_the_event_limit_is_refused_at_the_request_and_in_the_worker(
    ingestion_settings: Settings,
    api: ContractClient,
    import_dataset: Callable[..., uuid.UUID],  # noqa: F811
    sync_engine: Engine,
    variant_queue: InlineVariantQueue,
) -> None:
    dataset = import_fixture(import_dataset, "ranking-and-ties")  # 19 events
    job_id = _pending(ingestion_settings, dataset)
    small = ingestion_settings.model_copy(update={"variants_max_events": 18})
    assert VariantPipeline(sync_engine, small).run(job_id) is Outcome.FAILED
    failed = _job(sync_engine, job_id)
    assert failed is not None
    assert failed.error_code == "too_many_events"
    assert failed.error_detail == "19 events exceed the limit of 18"  # counts only
    assert _stored(sync_engine) == {"grouping": 0, "activity": 0, "variant": 0, "case": 0}

    app = create_app(small)
    app.dependency_overrides[get_variants_queue] = lambda: variant_queue
    with TestClient(app) as client:
        response = ContractClient(client).call(
            "POST", DATASET_VARIANTS, DATASET_VARIANTS.format(dataset_id=dataset)
        )
    assert response.status_code == 422
    problem = response.json()
    assert problem["type"] == "urn:pulse:problem:dataset-too-large"
    assert problem["detail"] == "The dataset has 19 events; the limit is 18."
    # At the limit it is accepted: 19 events, a limit of 19.
    exact = ingestion_settings.model_copy(update={"variants_max_events": 19})
    assert VariantPipeline(sync_engine, exact).run(_pending(exact, dataset)) is Outcome.COMPLETED


# --- the answers that the interface reads --------------------------------------------------

ID = "00000000-0000-4000-8000-000000000000"
IDENTIFIERS = {"id", "dataset_id", "grouping_id", "outcome_id"}
TIMES = {"created_at", "started_at", "finished_at"}
REPLACED = {
    **dict.fromkeys(IDENTIFIERS, ID),
    **dict.fromkeys(TIMES, "2026-01-01T00:00:00Z"),
    "dataset_fingerprint": "f" * 64,
    "next_cursor": "<cursor>",
}


def fixed(value: Any, key: str | None = None) -> Any:
    """What changes from run to run, replaced by fixed values: IDs, the dataset's fingerprint,
    cursors, timings, times of creation, start and finish, and library versions."""
    if isinstance(value, dict):
        if key == "timings":
            return dict.fromkeys(value, 1)
        if key == "library_versions":
            return {"pulse": "0.0.0", "python": "3.12.0", "polars": "0.0.0"}
        # The start and end of a case are worked-out facts of the log, not of the run.
        real = ("started_at", "ended_at") if "case_id" in value else ()
        return {k: v if k in real else fixed(v, k) for k, v in value.items()}
    if isinstance(value, list):
        return [fixed(item, key) for item in value]
    return value if value is None else REPLACED.get(str(key), value)


DIFFERING: list[str] = []


def assert_recorded(name: str, answer: Any) -> None:
    """The answer, as the interface tests read it, is the committed file. On a difference the
    new answer is written to ``dist/variant-responses/`` for the engineer to review and copy."""
    found = fixed(answer)
    path = RECORDED / f"{name}.json"
    if not path.exists() or json.loads(path.read_text()) != found:
        WRITTEN_HERE.mkdir(parents=True, exist_ok=True)
        (WRITTEN_HERE / f"{name}.json").write_text(
            json.dumps(found, indent=2, ensure_ascii=False) + "\n"
        )
        DIFFERING.append(name)  # every answer is written before the test fails


def test_the_recorded_answers_are_what_the_api_gives(
    ingestion_settings: Settings,
    api: ContractClient,
    waiting_api: ContractClient,
    import_dataset: Callable[..., uuid.UUID],  # noqa: F811
    sync_engine: Engine,
) -> None:
    DIFFERING.clear()
    dataset = import_fixture(import_dataset, "steps-and-lifecycle")
    pending = waiting_api.call(
        "POST", DATASET_VARIANTS, DATASET_VARIANTS.format(dataset_id=dataset)
    )
    assert pending.status_code == 202
    assert pending.json()["status"] == "pending"
    job_id = uuid.UUID(pending.json()["id"])
    small = ingestion_settings.model_copy(update={"variants_max_events": 5})
    assert VariantPipeline(sync_engine, small).run(job_id) is Outcome.FAILED
    failed = get(api, JOB, job_id=job_id)
    assert failed["status"] == "failed"
    done = request(api, dataset).json()  # a failed job does not block a new request
    assert done["status"] == "completed"
    assert done["id"] != str(job_id)
    grouping_id = done["outcome_id"]

    assert_recorded("job-pending", pending.json())
    assert_recorded("job-failed", failed)
    assert_recorded("job-completed", done)
    assert_recorded("grouping-list", get(api, DATASET_VARIANTS, dataset_id=dataset))
    assert_recorded("grouping", get(api, GROUPING, grouping_id=grouping_id))
    assert_recorded(
        "activities", get(api, ACTIVITIES, grouping_id=grouping_id, params={"limit": 2})
    )
    assert_recorded("ranking", get(api, RANKING, grouping_id=grouping_id, params={"limit": 3}))
    assert_recorded("variant", get(api, ONE_VARIANT, grouping_id=grouping_id, number=3))
    assert_recorded(
        "variant-steps",
        get(api, STEPS, grouping_id=grouping_id, number=2, params={"limit": 1}),
    )
    assert_recorded(
        "cases",
        get(api, CASES, grouping_id=grouping_id, params={"limit": 4, "with_other_events": True}),
    )
    assert not DIFFERING, f"not the committed answers: {DIFFERING}; the new ones: {WRITTEN_HERE}"


# --- jobs: concurrency, duplicates, fencing, retries ---------------------------------------


def _pending(settings: Settings, dataset: uuid.UUID) -> uuid.UUID:
    async def run() -> uuid.UUID:
        engine = create_async_engine(settings)
        try:
            async with create_sessionmaker(engine)() as session:
                job, _ = await service.request_grouping(
                    session, settings, RecordingQueue(), dataset
                )
                return job.id
        finally:
            await engine.dispose()

    return asyncio.run(run())


def _job(engine: Engine, job_id: uuid.UUID) -> VariantJob | None:
    with Session(engine) as session:
        return session.get(VariantJob, job_id)


def _stored(engine: Engine) -> dict[str, int]:
    with Session(engine) as session:
        return {
            name: int(session.scalar(select(func.count()).select_from(table)) or 0)
            for name, table in (
                ("grouping", VariantGrouping),
                ("activity", VariantActivity),
                ("variant", Variant),
                ("case", VariantCase),
            )
        }


NOTHING = {"grouping": 0, "activity": 0, "variant": 0, "case": 0}


@pytest.fixture
def tiny(import_dataset: Callable[..., uuid.UUID]) -> uuid.UUID:  # noqa: F811
    return import_dataset(SYNTHETIC / "itsm-tiny" / "events.csv", "tiny", MAPPING)


def test_concurrent_identical_requests_share_one_job(
    ingestion_settings: Settings, tiny: uuid.UUID, sync_engine: Engine
) -> None:
    sent = RecordingQueue()

    async def request_once() -> uuid.UUID:
        engine = create_async_engine(ingestion_settings)
        try:
            async with create_sessionmaker(engine)() as session:
                job, _ = await service.request_grouping(session, ingestion_settings, sent, tiny)
                return job.id
        finally:
            await engine.dispose()

    async def race() -> set[uuid.UUID]:
        return set(await asyncio.gather(*(request_once() for _ in range(8))))

    assert len(asyncio.run(race())) == 1
    assert len(sent.sent) == 1


def test_concurrent_workers_compute_a_job_once(
    ingestion_settings: Settings, tiny: uuid.UUID, sync_engine: Engine
) -> None:
    job_id = _pending(ingestion_settings, tiny)
    outcomes: list[Outcome] = []

    def work() -> None:
        outcomes.append(VariantPipeline(sync_engine, ingestion_settings).run(job_id))

    threads = [threading.Thread(target=work) for _ in range(4)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=60)
    assert outcomes.count(Outcome.COMPLETED) == 1
    assert set(outcomes) <= {Outcome.COMPLETED, Outcome.BUSY, Outcome.SKIPPED}
    assert _stored(sync_engine)["grouping"] == 1


def test_a_duplicate_delivery_is_skipped(
    ingestion_settings: Settings, tiny: uuid.UUID, sync_engine: Engine
) -> None:
    job_id = _pending(ingestion_settings, tiny)
    pipeline = VariantPipeline(sync_engine, ingestion_settings)

    assert (pipeline.run(job_id), pipeline.run(job_id)) == (Outcome.COMPLETED, Outcome.SKIPPED)
    assert _stored(sync_engine)["grouping"] == 1


def _steal_the_lease(engine: Engine, job_id: uuid.UUID) -> None:
    """Another worker takes the job: this attempt's lease ran out, and the other one claimed it."""
    with engine.begin() as connection:
        connection.execute(
            update(VariantJob).values(lease_expires_at=func.now() - text("interval '1 s'"))
        )
        assert claim(connection, job_id, "worker-b", 300) is not None


def test_a_stale_attempt_writes_nothing_and_a_later_one_completes_the_job_once(
    ingestion_settings: Settings,
    tiny: uuid.UUID,
    sync_engine: Engine,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    job_id = _pending(ingestion_settings, tiny)

    def slow(events: pl.DataFrame) -> Grouping:
        _steal_the_lease(sync_engine, job_id)
        return group(events)

    monkeypatch.setattr(variants_pipeline, "group", slow)
    stale = VariantPipeline(sync_engine, ingestion_settings, owner="worker-a").run(job_id)
    monkeypatch.setattr(variants_pipeline, "group", group)

    assert stale is Outcome.SKIPPED
    assert _stored(sync_engine) == NOTHING
    with sync_engine.begin() as connection:
        connection.execute(
            update(VariantJob).values(lease_expires_at=func.now() - text("interval '1 s'"))
        )
    assert VariantPipeline(sync_engine, ingestion_settings).run(job_id) is Outcome.COMPLETED
    job = _job(sync_engine, job_id)
    assert job is not None
    assert (job.status, job.attempts) == (VariantStatus.COMPLETED, 3)
    assert _stored(sync_engine)["grouping"] == 1


def test_the_publishing_transaction_is_fenced_too(
    ingestion_settings: Settings,
    tiny: uuid.UUID,
    sync_engine: Engine,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Without the heartbeat before it, the lease is still renewed first in the transaction that
    publishes, so a stale attempt fails there and rolls everything back."""
    job_id = _pending(ingestion_settings, tiny)

    def slow(events: pl.DataFrame) -> Grouping:
        _steal_the_lease(sync_engine, job_id)
        return group(events)

    monkeypatch.setattr(variants_pipeline, "group", slow)
    monkeypatch.setattr(VariantPipeline, "_heartbeat", lambda self, job: None)

    stale = VariantPipeline(sync_engine, ingestion_settings, owner="worker-a").run(job_id)

    assert stale is Outcome.SKIPPED
    assert _stored(sync_engine) == NOTHING


def test_a_transient_error_releases_the_job_for_the_retry(
    ingestion_settings: Settings,
    tiny: uuid.UUID,
    sync_engine: Engine,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    job_id = _pending(ingestion_settings, tiny)
    real = read_trace_events

    def flaky(*args: Any) -> Any:
        monkeypatch.setattr(variants_pipeline, "read_trace_events", real)
        raise OperationalError("COPY", {}, Exception("connection reset"))

    monkeypatch.setattr(variants_pipeline, "read_trace_events", flaky)
    with pytest.raises(OperationalError):
        VariantPipeline(sync_engine, ingestion_settings).run(job_id)

    assert VariantPipeline(sync_engine, ingestion_settings).run(job_id) is Outcome.COMPLETED


def test_attempts_are_bounded(
    ingestion_settings: Settings, tiny: uuid.UUID, sync_engine: Engine
) -> None:
    job_id = _pending(ingestion_settings, tiny)
    with sync_engine.begin() as connection:
        connection.execute(
            update(VariantJob).values(attempts=ingestion_settings.variants_max_attempts)
        )

    assert VariantPipeline(sync_engine, ingestion_settings).run(job_id) is Outcome.FAILED
    job = _job(sync_engine, job_id)
    assert job is not None
    assert job.error_code == "attempts_exhausted"
    assert _stored(sync_engine) == NOTHING


# --- deletion ------------------------------------------------------------------------------


def _delete_dataset(engine: Engine, dataset: uuid.UUID) -> None:
    with engine.begin() as connection:
        connection.execute(text("DELETE FROM dataset WHERE id = :id"), {"id": dataset})


def test_deleting_the_dataset_removes_the_grouping_its_rows_and_its_jobs(
    api: ContractClient, tiny: uuid.UUID, sync_engine: Engine
) -> None:
    grouped(api, tiny)
    stored = _stored(sync_engine)
    assert stored["grouping"] == 1
    assert stored["activity"] == 7
    assert stored["variant"] == 3
    assert stored["case"] == 4

    _delete_dataset(sync_engine, tiny)

    assert _stored(sync_engine) == NOTHING
    with Session(sync_engine) as session:
        assert session.scalar(select(func.count()).select_from(VariantJob)) == 0


def test_a_dataset_deleted_before_the_job_leaves_nothing(
    ingestion_settings: Settings, tiny: uuid.UUID, sync_engine: Engine
) -> None:
    job_id = _pending(ingestion_settings, tiny)
    _delete_dataset(sync_engine, tiny)

    assert VariantPipeline(sync_engine, ingestion_settings).run(job_id) is Outcome.SKIPPED
    assert _job(sync_engine, job_id) is None
    assert _stored(sync_engine) == NOTHING


def test_a_dataset_deleted_during_the_computation_stores_nothing(
    ingestion_settings: Settings,
    tiny: uuid.UUID,
    sync_engine: Engine,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    job_id = _pending(ingestion_settings, tiny)

    def deleting(events: pl.DataFrame) -> Grouping:
        _delete_dataset(sync_engine, tiny)
        return group(events)

    monkeypatch.setattr(variants_pipeline, "group", deleting)

    # The job went with its dataset: the next renewal finds no row, and nothing is stored.
    assert VariantPipeline(sync_engine, ingestion_settings).run(job_id) is Outcome.SKIPPED
    assert _job(sync_engine, job_id) is None
    assert _stored(sync_engine) == NOTHING


class _DeletionWaits(GroupingComputation):
    """A deletion arrives during publication: it waits for the dataset lock, then cascades."""

    def __init__(self, engine: Engine, dataset: uuid.UUID) -> None:
        self.engine = engine
        self.dataset = dataset
        self.deleter: threading.Thread | None = None

    def publish(self, connection: Any, job: Any, result: Any, checksum: str) -> uuid.UUID:
        self.deleter = threading.Thread(target=_delete_dataset, args=(self.engine, self.dataset))
        self.deleter.start()
        self.deleter.join(timeout=1)
        assert self.deleter.is_alive()  # held back by FOR KEY SHARE on the dataset
        return super().publish(connection, job, result, checksum)


def test_a_deletion_during_publication_waits_and_then_removes_the_grouping(
    ingestion_settings: Settings,
    tiny: uuid.UUID,
    sync_engine: Engine,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    job_id = _pending(ingestion_settings, tiny)
    computation = _DeletionWaits(sync_engine, tiny)
    monkeypatch.setitem(variants_pipeline.COMPUTATIONS, VariantKind.GROUPING, computation)

    assert VariantPipeline(sync_engine, ingestion_settings).run(job_id) is Outcome.COMPLETED

    assert computation.deleter is not None
    computation.deleter.join(timeout=10)
    assert _stored(sync_engine) == NOTHING


# --- a job that cannot run, and results that must not be stored ----------------------------


def test_a_job_for_another_algorithm_version_fails_explicitly(
    ingestion_settings: Settings, tiny: uuid.UUID, sync_engine: Engine
) -> None:
    job_id = _pending(ingestion_settings, tiny)
    with sync_engine.begin() as connection:
        connection.execute(update(VariantJob).values(algorithm_version="0.9.0"))

    assert VariantPipeline(sync_engine, ingestion_settings).run(job_id) is Outcome.FAILED
    job = _job(sync_engine, job_id)
    assert job is not None
    assert job.error_code == "algorithm_version_mismatch"
    assert _stored(sync_engine) == NOTHING


@pytest.mark.parametrize("kind", [VariantKind.CLUSTERING])
def test_a_kind_of_job_that_this_worker_does_not_run_fails_explicitly(
    ingestion_settings: Settings,
    tiny: uuid.UUID,
    sync_engine: Engine,
    kind: VariantKind,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    job_id = _pending(ingestion_settings, tiny)
    with sync_engine.begin() as connection:
        connection.execute(update(VariantJob).values(kind=kind))
    monkeypatch.delitem(variants_pipeline.COMPUTATIONS, kind)  # as an older worker would be

    assert VariantPipeline(sync_engine, ingestion_settings).run(job_id) is Outcome.FAILED
    job = _job(sync_engine, job_id)
    assert job is not None
    assert job.error_code == "algorithm_version_mismatch"
    assert str(kind.value) in (job.error_detail or "")


def test_a_job_whose_dataset_changed_fails_explicitly(
    ingestion_settings: Settings, tiny: uuid.UUID, sync_engine: Engine
) -> None:
    job_id = _pending(ingestion_settings, tiny)
    with sync_engine.begin() as connection:
        connection.execute(update(VariantJob).values(dataset_fingerprint="0" * 64))

    assert VariantPipeline(sync_engine, ingestion_settings).run(job_id) is Outcome.FAILED
    job = _job(sync_engine, job_id)
    assert job is not None
    assert job.error_code == "dataset_changed"
    assert _stored(sync_engine) == NOTHING


def _without_a_case(grouping: Grouping) -> Grouping:
    return replace(grouping, cases=grouping.cases.slice(1))


def _with_one_step_too_many(grouping: Grouping) -> Grouping:
    return replace(grouping, totals=replace(grouping.totals, steps=grouping.totals.steps + 1))


def _with_a_wrong_count(grouping: Grouping) -> Grouping:
    first = pl.col("number") == 1
    counted = pl.when(first).then(pl.col("cases") + 1).otherwise(pl.col("cases"))
    return replace(grouping, variants=grouping.variants.with_columns(counted.alias("cases")))


def _with_a_wrong_rank(grouping: Grouping) -> Grouping:
    first = pl.col("number") == 1
    ranked = pl.when(first).then(pl.col("rank") + 1).otherwise(pl.col("rank"))
    return replace(grouping, variants=grouping.variants.with_columns(ranked.alias("rank")))


def _with_the_same_place_twice(grouping: Grouping) -> Grouping:
    placed = pl.when(pl.col("position") == 2).then(1).otherwise(pl.col("position"))
    return replace(
        grouping,
        variants=grouping.variants.with_columns(placed.cast(pl.Int32).alias("position")),
    )


def _with_a_name_twice(grouping: Grouping) -> Grouping:
    return replace(
        grouping, activities=grouping.activities.with_columns(pl.lit("Close").alias("activity"))
    )


def _with_a_case_in_no_variant_that_has_a_step(grouping: Grouping) -> Grouping:
    return replace(
        grouping,
        cases=grouping.cases.with_columns(pl.lit(None, dtype=pl.Int32).alias("variant_number")),
    )


@pytest.mark.parametrize(
    "corrupt",
    [
        _without_a_case,
        _with_one_step_too_many,
        _with_a_wrong_count,
        _with_a_wrong_rank,
        _with_the_same_place_twice,
        _with_a_name_twice,
        _with_a_case_in_no_variant_that_has_a_step,
    ],
)
def test_each_invariant_failure_stores_nothing(
    ingestion_settings: Settings,
    tiny: uuid.UUID,
    sync_engine: Engine,
    monkeypatch: pytest.MonkeyPatch,
    corrupt: Callable[[Grouping], Grouping],
) -> None:
    job_id = _pending(ingestion_settings, tiny)
    monkeypatch.setattr(variants_pipeline, "group", lambda events: corrupt(group(events)))

    assert VariantPipeline(sync_engine, ingestion_settings).run(job_id) is Outcome.FAILED

    job = _job(sync_engine, job_id)
    assert job is not None
    assert job.error_code == "invariant_violation"
    assert job.error_detail == "the computed result failed its consistency checks"
    assert _stored(sync_engine) == NOTHING


def test_events_that_are_not_the_datasets_are_never_stored(
    ingestion_settings: Settings,
    tiny: uuid.UUID,
    sync_engine: Engine,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    job_id = _pending(ingestion_settings, tiny)
    real = read_trace_events
    monkeypatch.setattr(variants_pipeline, "read_trace_events", lambda *a: real(*a).slice(1))

    assert VariantPipeline(sync_engine, ingestion_settings).run(job_id) is Outcome.FAILED

    job = _job(sync_engine, job_id)
    assert job is not None
    assert job.error_code == "invariant_violation"
    assert _stored(sync_engine) == NOTHING


def test_an_unexpected_error_fails_the_job_without_a_name_or_a_case(
    ingestion_settings: Settings,
    tiny: uuid.UUID,
    sync_engine: Engine,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    job_id = _pending(ingestion_settings, tiny)

    def broken(events: pl.DataFrame) -> Grouping:
        raise RuntimeError("INC-1 Register incident")

    monkeypatch.setattr(variants_pipeline, "group", broken)

    assert VariantPipeline(sync_engine, ingestion_settings).run(job_id) is Outcome.FAILED
    job = _job(sync_engine, job_id)
    assert job is not None
    assert job.error_code == "internal_error"
    assert "INC-1" not in (job.error_detail or "")
    assert _stored(sync_engine) == NOTHING


def test_recomputing_a_stored_grouping_with_another_checksum_overwrites_nothing(
    ingestion_settings: Settings,
    tiny: uuid.UUID,
    sync_engine: Engine,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    first = _pending(ingestion_settings, tiny)
    assert VariantPipeline(sync_engine, ingestion_settings).run(first) is Outcome.COMPLETED
    with Session(sync_engine) as session:
        stored = session.scalars(select(VariantGrouping.checksum)).one()
    # A second job for the same inputs, as a version that gave another answer would make it.
    with sync_engine.begin() as connection:
        connection.execute(update(VariantJob).values(status=VariantStatus.FAILED))
    second = _pending(ingestion_settings, tiny)
    monkeypatch.setattr(GroupingComputation, "checksum", lambda self, result: "0" * 64)

    assert VariantPipeline(sync_engine, ingestion_settings).run(second) is Outcome.FAILED

    job = _job(sync_engine, second)
    assert job is not None
    assert job.error_code == "internal_error"
    with Session(sync_engine) as session:
        assert session.scalars(select(VariantGrouping.checksum)).one() == stored


# --- constraints and triggers: what the drift test does not see ----------------------------


def test_stored_results_are_immutable(
    api: ContractClient, tiny: uuid.UUID, sync_engine: Engine
) -> None:
    grouped(api, tiny)
    for statement in (
        "UPDATE variant_grouping SET checksum = 'x'",
        "UPDATE variant_activity SET steps = 0",
        "UPDATE variant SET cases = 0",
        "UPDATE variant_case SET other_events = 1",
    ):
        with pytest.raises(DBAPIError, match="immutable"), sync_engine.begin() as connection:
            connection.execute(text(statement))
    # Rows leave only by cascade, and a no-op update is refused as well.
    with pytest.raises(DBAPIError, match="immutable"), sync_engine.begin() as connection:
        connection.execute(text("UPDATE variant SET cases = cases"))


def _job_values(**overrides: Any) -> dict[str, Any]:
    return {
        "id": uuid.uuid4(),
        "kind": "grouping",
        "status": "pending",
        "key": "k" * 64,
        **overrides,
    }


INSERT_JOB = text(
    """
    INSERT INTO variant_job (id, dataset_id, kind, status, cache_key, dataset_fingerprint,
        algorithm, algorithm_version, config, attempts)
    VALUES (:id, :dataset, :kind, :status, :key, :sha, 'variant-grouping', '1.0.0',
        CAST('{}' AS jsonb), 0)
    """
)


@pytest.mark.parametrize(
    ("column", "wrong", "constraint"),
    [
        ("kind", "ranking", "ck_variant_job_variant_kind"),
        ("kind", "", "ck_variant_job_variant_kind"),
        ("status", "paused", "ck_variant_job_variant_status"),
        ("status", "Failed", "ck_variant_job_variant_status"),
    ],
)
def test_a_check_constraint_refuses_a_wrong_value(
    tiny: uuid.UUID, sync_engine: Engine, column: str, wrong: str, constraint: str
) -> None:
    values = {**_job_values(dataset=tiny, sha="s" * 64), column: wrong}
    with pytest.raises(IntegrityError, match=constraint), sync_engine.begin() as connection:
        connection.execute(INSERT_JOB, values)
    for kind in ("grouping", "comparison", "clustering"):  # the three that are allowed
        for status in ("pending", "running", "completed", "failed"):
            allowed = _job_values(
                dataset=tiny, sha="s" * 64, kind=kind, status=status, key=f"{kind}{status}"
            )
            with sync_engine.begin() as connection:
                connection.execute(INSERT_JOB, allowed)


def test_a_request_after_a_failed_job_creates_a_new_job_and_two_live_ones_cannot_exist(
    ingestion_settings: Settings, tiny: uuid.UUID, sync_engine: Engine
) -> None:
    first = _pending(ingestion_settings, tiny)
    small = ingestion_settings.model_copy(update={"variants_max_events": 1})
    assert VariantPipeline(sync_engine, small).run(first) is Outcome.FAILED
    second = _pending(ingestion_settings, tiny)  # the partial unique index lets it in
    assert second != first
    assert _job(sync_engine, first).status is VariantStatus.FAILED  # type: ignore[union-attr]
    assert _job(sync_engine, second).status is VariantStatus.PENDING  # type: ignore[union-attr]
    assert _pending(ingestion_settings, tiny) == second  # now a live one is shared
    key = _job(sync_engine, second).cache_key  # type: ignore[union-attr]

    # Directly: a third live job with the same key is refused, a failed one is not.
    live = _job_values(dataset=tiny, sha="s" * 64, key=key)
    with (
        pytest.raises(IntegrityError, match="uq_variant_job_live_cache_key"),
        sync_engine.begin() as connection,
    ):
        connection.execute(INSERT_JOB, live)
    with sync_engine.begin() as connection:
        connection.execute(INSERT_JOB, {**live, "id": uuid.uuid4(), "status": "failed"})
    with Session(sync_engine) as session:
        found = session.scalars(select(VariantJob.status).where(VariantJob.cache_key == key))
        statuses = sorted(found.all())
    assert statuses == [VariantStatus.FAILED, VariantStatus.FAILED, VariantStatus.PENDING]


def test_the_keys_and_unique_indexes_of_the_result_tables_refuse_duplicates(
    api: ContractClient, tiny: uuid.UUID, sync_engine: Engine
) -> None:
    grouped(api, tiny)
    duplicates = {
        "position of a variant": (
            "INSERT INTO variant SELECT grouping_id, 99, position, rank, tied, cases, "
            "order_dependent_cases, step_count, first_activity, last_activity, steps "
            "FROM variant WHERE number = 1",
            "uq_variant_position",
        ),
        "name of an activity": (
            "INSERT INTO variant_activity SELECT grouping_id, 99, activity, steps, other_events "
            "FROM variant_activity WHERE number = 1",
            "uq_variant_activity_activity",
        ),
        "number of a variant": (
            "INSERT INTO variant SELECT grouping_id, number, 99, rank, tied, cases, "
            "order_dependent_cases, step_count, first_activity, last_activity, steps "
            "FROM variant WHERE number = 1",
            "pk_variant",
        ),
        "case": (
            "INSERT INTO variant_case SELECT * FROM variant_case WHERE case_id = 'INC-1'",
            "pk_variant_case",
        ),
        "cache key of a grouping": (
            "INSERT INTO variant_grouping SELECT gen_random_uuid(), dataset_id, cache_key, "
            "dataset_fingerprint, checksum, algorithm, algorithm_version, schema_version, config, "
            "events, steps, other_events, cases, cases_with_steps, cases_with_other_events, "
            "order_dependent_cases, variants, activities, library_versions, created_at "
            "FROM variant_grouping",
            "uq_variant_grouping_cache_key",
        ),
    }
    for statement, constraint in duplicates.values():
        with pytest.raises(IntegrityError, match=constraint), sync_engine.begin() as connection:
            connection.execute(text(statement))
    assert _stored(sync_engine) == {"grouping": 1, "activity": 7, "variant": 3, "case": 4}


def test_a_case_cannot_name_a_variant_that_does_not_exist_and_may_name_none(
    api: ContractClient, tiny: uuid.UUID, sync_engine: Engine
) -> None:
    grouped(api, tiny)
    insert = text(
        "INSERT INTO variant_case (grouping_id, case_id, variant_number, started_us, ended_us, "
        "other_events) SELECT id, CAST(:case AS text), CAST(:number AS integer), 0, 0, 0 "
        "FROM variant_grouping"
    )
    with (
        pytest.raises(IntegrityError, match="fk_variant_case_grouping_id_variant"),
        sync_engine.begin() as connection,
    ):
        connection.execute(insert, {"case": "X-1", "number": 99})
    with sync_engine.begin() as connection:  # no variant: a case without a step
        connection.execute(insert, {"case": "X-2", "number": None})
    assert _stored(sync_engine)["case"] == 5
    with sync_engine.begin() as connection:
        removed = connection.execute(text("DELETE FROM variant_grouping")).rowcount
    assert removed == 1
    assert _stored(sync_engine) == NOTHING  # the cascade took every row with its grouping


# --- recovery and the Celery tasks ---------------------------------------------------------


def test_a_lost_message_is_handed_over_by_the_reconciler(
    ingestion_settings: Settings, tiny: uuid.UUID, sync_engine: Engine
) -> None:
    job_id = _pending(ingestion_settings, tiny)
    sent = RecordingQueue()

    assert JOBS.requeue_stale(sync_engine, sent, grace_seconds=0) == (1, 0)
    assert sent.sent == [job_id]


def test_the_tasks_run_variants_and_reconciliation(
    ingestion_settings: Settings,
    tiny: uuid.UUID,
    sync_engine: Engine,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(tasks, "_engine", lambda: sync_engine)
    monkeypatch.setattr(tasks, "get_settings", lambda: ingestion_settings)
    monkeypatch.setattr(tasks, "VariantQueue", lambda _app: RecordingQueue())
    job_id = _pending(ingestion_settings, tiny)

    assert tasks.run_variants.apply(args=(str(job_id),)).get() == "completed"
    assert tasks.run_variants.apply(args=(str(job_id),)).get() == "skipped"
    assert tasks.reconcile_variants.apply().get() == {"requeued_pending": 0, "requeued_expired": 0}


# --- cursors, parameters, errors and the timeout -------------------------------------------


def _forged(*key: Any, scope: str) -> str:
    return encode_cursor(list(key), scope=scope)


def test_cursors_belong_to_their_own_list(
    api: ContractClient,
    import_dataset: Callable[..., uuid.UUID],  # noqa: F811
) -> None:
    first = grouped(api, import_fixture(import_dataset, "ranking-and-ties"))
    other = grouped(api, import_fixture(import_dataset, "same-instant"))
    ranking = get(api, RANKING, grouping_id=first, params={"limit": 2})["next_cursor"]
    cases = get(api, CASES, grouping_id=first, params={"limit": 2})["next_cursor"]
    activities = get(api, ACTIVITIES, grouping_id=first, params={"limit": 2})["next_cursor"]
    steps = get(api, STEPS, grouping_id=first, number=1, params={"limit": 1})["next_cursor"]
    variant_cases = get(api, CASES, grouping_id=first, params={"limit": 1, "variant": 1})

    # Each list refuses another list's cursor, the same list's cursor for another grouping, and
    # its own cursor with other parameters.
    wrong: list[tuple[str, dict[str, Any], dict[str, Any]]] = [
        (RANKING, {"grouping_id": first}, {"cursor": cases}),
        (CASES, {"grouping_id": first}, {"cursor": ranking}),
        (ACTIVITIES, {"grouping_id": first}, {"cursor": ranking}),
        (RANKING, {"grouping_id": first}, {"cursor": activities}),
        (RANKING, {"grouping_id": other}, {"cursor": ranking}),
        (CASES, {"grouping_id": other}, {"cursor": cases}),
        (STEPS, {"grouping_id": first, "number": 2}, {"cursor": steps}),
        (STEPS, {"grouping_id": first, "number": 1}, {"cursor": ranking}),
        (CASES, {"grouping_id": first}, {"cursor": variant_cases["next_cursor"]}),
        (CASES, {"grouping_id": first}, {"cursor": cases, "order_dependent": True}),
        (CASES, {"grouping_id": first}, {"cursor": cases, "without_steps": False}),
        (CASES, {"grouping_id": first}, {"cursor": cases, "variant": 1}),
    ]
    for template, values, params in wrong:
        problem = refused(api, template, 400, params=params, **values)
        assert problem["type"] == "urn:pulse:problem:cursor-mismatch", (template, params)
    # The list of a dataset's groupings: another list's cursor is refused before anything is read.
    other_list = _forged("2026-01-01T00:00:00+00:00", str(uuid.uuid4()), scope="x")
    problem = refused(
        api, DATASET_VARIANTS, 400, dataset_id=uuid.uuid4(), params={"cursor": other_list}
    )
    assert problem["type"] == "urn:pulse:problem:cursor-mismatch"


def test_a_forged_cursor_is_a_bad_request_and_never_a_server_error(
    api: ContractClient,
    import_dataset: Callable[..., uuid.UUID],  # noqa: F811
    tiny: uuid.UUID,
) -> None:
    grouping_id = grouped(api, tiny)
    comparison_id = compared(api, grouping_id, {}, {})
    two_to_31 = 2**31
    grouping, comparison = {"grouping_id": grouping_id}, {"comparison_id": comparison_id}
    lists: dict[str, tuple[dict[str, str], dict[str, str], str]] = {
        RANKING: (grouping, {}, cursor_scope("variant-ranking/1", grouping_id)),
        ACTIVITIES: (grouping, {}, cursor_scope("variant-activities/1", grouping_id)),
        CASES: (grouping, {}, cursor_scope("variant-cases/1", grouping_id, None, None, None, None)),
        ITEMS: (
            comparison,
            {},
            cursor_scope("variant-comparison-items/1", comparison_id, None, None),
        ),
        COMPARED_CASES: (
            comparison,
            {"side": "a"},
            cursor_scope("variant-comparison-cases/1", comparison_id, "a", None, None),
        ),
    }
    # A lone surrogate is valid JSON and no text that a database can be asked about.
    surrogate = "a\ud800b"
    forged: list[tuple[str, list[Any]]] = [
        (RANKING, ["x"]),
        (RANKING, [True]),
        (RANKING, [-1]),
        (RANKING, [two_to_31]),
        (RANKING, [1.5]),
        (RANKING, [None]),
        (RANKING, [1, 2]),
        (ACTIVITIES, ["1"]),
        (ACTIVITIES, [-5]),
        (CASES, [7]),
        (CASES, [None]),
        (CASES, ["a\x00b"]),
        (CASES, ["a", "b"]),
        (CASES, [surrogate]),
        (ITEMS, ["1"]),
        (ITEMS, [-1]),
        (ITEMS, [two_to_31]),
        (ITEMS, [surrogate]),
        (COMPARED_CASES, [7]),
        (COMPARED_CASES, ["a\x00b"]),
        (COMPARED_CASES, [surrogate]),
    ]
    for template, key in forged:
        values, params, scope = lists[template]
        cursor = _forged(*key, scope=scope)
        problem = refused(api, template, 400, params={**params, "cursor": cursor}, **values)
        assert problem["type"] == "urn:pulse:problem:invalid-cursor", (template, key)
    for garbage in ("not-a-cursor", "e30", "W10", base64.urlsafe_b64encode(b"[[[[").decode()):
        for template, (values, params, _) in lists.items():
            problem = refused(api, template, 400, params={**params, "cursor": garbage}, **values)
            assert problem["type"] == "urn:pulse:problem:invalid-cursor"

    # The groupings list: a time without an offset, text that is no time, a bad ID.
    scope = cursor_scope("variant-groupings/1", tiny)
    for key in (
        ["2026-01-01T00:00:00", str(uuid.uuid4())],
        ["yesterday", str(uuid.uuid4())],
        # Dates that only exist with their offset: outside UTC's years 1 to 9999
        ["0001-01-01T00:00:00+14:00", str(uuid.uuid4())],
        ["9999-12-31T23:59:59-14:00", str(uuid.uuid4())],
        ["2026-01-01T00:00:00+00:00", "not-an-id"],
        [5, str(uuid.uuid4())],
        ["2026-01-01T00:00:00+00:00", 5],
    ):
        problem = refused(
            api,
            DATASET_VARIANTS,
            400,
            dataset_id=tiny,
            params={"cursor": _forged(*key, scope=scope)},
        )
        assert problem["type"] == "urn:pulse:problem:invalid-cursor", key


def test_the_largest_positions_are_valid_cursors_that_end_a_list(
    api: ContractClient, tiny: uuid.UUID
) -> None:
    grouping_id = grouped(api, tiny)
    last = 2**31 - 1
    for template, name in ((RANKING, "variant-ranking/1"), (ACTIVITIES, "variant-activities/1")):
        scope = cursor_scope(name, grouping_id)
        page = get(
            api, template, grouping_id=grouping_id, params={"cursor": _forged(last, scope=scope)}
        )
        assert page == {**page, "items": [], "next_cursor": None}
    scope = cursor_scope("variant-steps/1", grouping_id, 1)
    page = get(
        api,
        STEPS,
        grouping_id=grouping_id,
        number=1,
        params={"cursor": _forged(last, scope=scope), "limit": 500},
    )
    assert page == {"items": [], "next_cursor": None}


def test_requests_for_what_does_not_exist_or_is_not_valid_are_problems(
    api: ContractClient, tiny: uuid.UUID
) -> None:
    grouping_id = grouped(api, tiny)
    nothing = uuid.uuid4()
    for template, values, kind in (
        (JOB, {"job_id": nothing}, "variant-job-not-found"),
        (GROUPING, {"grouping_id": nothing}, "variant-grouping-not-found"),
        (ACTIVITIES, {"grouping_id": nothing}, "variant-grouping-not-found"),
        (RANKING, {"grouping_id": nothing}, "variant-grouping-not-found"),
        (CASES, {"grouping_id": nothing}, "variant-grouping-not-found"),
        (ONE_VARIANT, {"grouping_id": nothing, "number": 1}, "variant-grouping-not-found"),
        (ONE_VARIANT, {"grouping_id": grouping_id, "number": 99}, "variant-not-found"),
        (STEPS, {"grouping_id": grouping_id, "number": 99}, "variant-not-found"),
        (DATASET_VARIANTS, {"dataset_id": nothing}, "dataset-not-found"),
    ):
        problem = refused(api, template, 404, **values)
        assert problem["type"] == f"urn:pulse:problem:{kind}", (template, values)
    response = api.call("POST", DATASET_VARIANTS, DATASET_VARIANTS.format(dataset_id=nothing))
    assert response.status_code == 404
    assert response.json()["type"] == "urn:pulse:problem:dataset-not-found"
    unknown_variant = refused(api, CASES, 404, grouping_id=grouping_id, params={"variant": 99})
    assert unknown_variant["type"] == "urn:pulse:problem:variant-not-found"
    invalid: list[tuple[str, dict[str, Any], dict[str, Any]]] = [
        (RANKING, {"grouping_id": grouping_id}, {"limit": 101}),
        (RANKING, {"grouping_id": grouping_id}, {"limit": 0}),
        (DATASET_VARIANTS, {"dataset_id": tiny}, {"limit": 101}),
        (CASES, {"grouping_id": grouping_id}, {"limit": 501}),
        (ACTIVITIES, {"grouping_id": grouping_id}, {"limit": 501}),
        (STEPS, {"grouping_id": grouping_id, "number": 1}, {"limit": 501}),
        (CASES, {"grouping_id": grouping_id}, {"variant": 0}),
        (CASES, {"grouping_id": grouping_id}, {"order_dependent": "maybe"}),
    ]
    for template, values, params in invalid:
        assert refused(api, template, 422, params=params, **values)["status"] == 422
    zero = api.call("GET", ONE_VARIANT, ONE_VARIANT.format(grouping_id=grouping_id, number=0))
    assert zero.status_code == 422
    assert get(api, RANKING, grouping_id=grouping_id, params={"limit": 100})["items"]


def test_a_list_that_outlasts_the_provenance_timeout_is_a_problem(
    ingestion_settings: Settings,
    api: ContractClient,
    tiny: uuid.UUID,
    variant_queue: InlineVariantQueue,
) -> None:
    grouping_id = grouped(api, tiny)
    job = request(api, tiny).json()["id"]
    comparison_id = compared(api, grouping_id, {}, {})
    clustering_id = clustered(ingestion_settings, variant_queue, grouping_id)
    since = {"from": "2026-01-01T00:00:00Z"}
    one, members = {"clustering_id": clustering_id}, "variant_cluster_member"
    requests: list[tuple[str, dict[str, Any], dict[str, Any], str]] = [
        (CLUSTERINGS, {"grouping_id": grouping_id}, {}, "variant_clustering"),
        (CLUSTERING, one, {}, "variant_clustering"),
        (CLUSTERS, one, {}, members),
        (MEMBERS, one, {"representative": 1}, members),
        (EXCLUDED, one, {"reason": "too_long"}, "variant"),
        (DIFFERENCE, {"grouping_id": grouping_id, "number": 1}, {"from": 2}, "variant"),
        (RANKING, {"grouping_id": grouping_id}, since, "variant_case"),
        (CASES, {"grouping_id": grouping_id}, since, "variant_case"),
        (COMPARISONS, {"grouping_id": grouping_id}, {}, "variant_comparison"),
        (COMPARISON, {"comparison_id": comparison_id}, {}, "variant_comparison"),
        (ITEMS, {"comparison_id": comparison_id}, {}, "variant_comparison_item"),
        (COMPARED_CASES, {"comparison_id": comparison_id}, {"side": "a"}, "variant_case"),
        (JOB, {"job_id": job}, {}, "variant_job"),
        (DATASET_VARIANTS, {"dataset_id": tiny}, {}, "variant_grouping"),
        (GROUPING, {"grouping_id": grouping_id}, {}, "variant_grouping"),
        (ACTIVITIES, {"grouping_id": grouping_id}, {}, "variant_activity"),
        (RANKING, {"grouping_id": grouping_id}, {}, "variant"),
        (ONE_VARIANT, {"grouping_id": grouping_id, "number": 1}, {}, "variant"),
        (STEPS, {"grouping_id": grouping_id, "number": 1}, {}, "variant"),
        (CASES, {"grouping_id": grouping_id}, {}, "variant_case"),
        (CASES, {"grouping_id": grouping_id}, {"variant": 1}, "variant_case"),
    ]
    quick = ingestion_settings.model_copy(update={"provenance_timeout_ms": 100})
    app = create_app(quick)
    app.dependency_overrides[get_variants_queue] = lambda: variant_queue
    engine = create_sync_engine(ingestion_settings)
    sent: list[tuple[str, str, dict[str, Any], dict[str, Any], str]] = [
        ("GET", template, values, {"params": params}, table)
        for template, values, params, table in requests
    ]
    # A request for a comparison reads the grouping and its activity names before it writes.
    both: dict[str, Any] = {"json": {"a": {}, "b": {}}}
    for table in ("variant_grouping", "variant_activity"):
        sent.append(("POST", COMPARISONS, {"grouping_id": grouping_id}, both, table))
    sent.append(("POST", CLUSTERINGS, {"grouping_id": grouping_id}, {}, "variant_grouping"))
    try:
        with TestClient(app) as client:
            for method, template, values, arguments, table in sent:
                answers: list[Any] = []
                url = template.format(**values)
                call = threading.Thread(
                    target=lambda a=answers, m=method, t=template, u=url, k=arguments: a.append(
                        ContractClient(client).call(m, t, u, **k)
                    )
                )
                with engine.begin() as blocker:
                    # another transaction holds the table, so the read waits for it
                    blocker.execute(text(f"LOCK TABLE {table} IN ACCESS EXCLUSIVE MODE"))
                    call.start()
                    call.join(3)  # an unbounded query is still waiting here
                call.join()  # ... and is released when the lock is
                (response,) = answers
                assert response.status_code == 503, (method, url, table, response.status_code)
                assert response.json()["type"] == "urn:pulse:problem:provenance-timeout"
                assert "stopped after 100 ms" in response.json()["detail"]
    finally:
        engine.dispose()


def test_demo_mode_refuses_requests_and_serves_what_was_prepared(
    ingestion_settings: Settings,
    api: ContractClient,
    tiny: uuid.UUID,
    sync_engine: Engine,
    variant_queue: InlineVariantQueue,
) -> None:
    grouping_id = grouped(api, tiny)
    comparison_id = compared(api, grouping_id, {}, {})
    demo = ingestion_settings.model_copy(update={"mode": Mode.DEMO, "docs_enabled": False})
    app = create_app(demo)
    app.dependency_overrides[get_variants_queue] = lambda: variant_queue
    sent = len(variant_queue.sent)
    with TestClient(app) as client:
        demo_api = ContractClient(client)
        refusal = demo_api.client.post(DATASET_VARIANTS.format(dataset_id=tiny))
        assert refusal.status_code == 403
        assert refusal.json()["type"] == "urn:pulse:problem:demo-read-only"
        assert refusal.json()["detail"]
        refusal = demo_api.client.post(
            COMPARISONS.format(grouping_id=grouping_id), json={"a": {}, "b": {}}
        )
        assert refusal.status_code == 403
        assert refusal.json()["type"] == "urn:pulse:problem:demo-read-only"
        assert get(demo_api, COMPARISON, comparison_id=comparison_id)["id"] == comparison_id
        # Visitors read what was prepared.
        assert get(demo_api, GROUPING, grouping_id=grouping_id)["id"] == grouping_id
        assert get(demo_api, RANKING, grouping_id=grouping_id)["items"]
        assert len(get(demo_api, CASES, grouping_id=grouping_id)["items"]) == 4
    assert len(variant_queue.sent) == sent
    assert _stored(sync_engine)["grouping"] == 1


# --- the contract --------------------------------------------------------------------------


def _reachable(schemas: dict[str, Any], start: set[str]) -> set[str]:
    found: set[str] = set()
    todo = list(start)
    while todo:
        name = todo.pop()
        if name in found:
            continue
        found.add(name)
        todo.extend(
            ref.rsplit("/", 1)[-1]
            for ref in _refs(schemas[name])
            if ref.rsplit("/", 1)[-1] in schemas
        )
    return found


def _refs(value: Any) -> Iterator[str]:
    if isinstance(value, dict):
        for key, item in value.items():
            if key == "$ref":
                yield str(item)
            else:
                yield from _refs(item)
    elif isinstance(value, list):
        for item in value:
            yield from _refs(item)


def test_no_member_of_an_answer_is_a_free_form_dictionary(api: ContractClient) -> None:
    document = api.document
    schemas = document["components"]["schemas"]
    start = {
        ref.rsplit("/", 1)[-1]
        for path, operations in document["paths"].items()
        if "variant" in path
        for operation in operations.values()
        for ref in _refs(operation["responses"])
    }
    assert {"VariantJob", "VariantGrouping", "VariantRankingPage", "VariantCasePage"} <= start
    for name in sorted(_reachable(schemas, start - {"ProblemDetail"}) - {"ProblemDetail"}):
        for member, definition in schemas[name].get("properties", {}).items():
            branches = definition.get("anyOf", [definition])
            for branch in branches:
                free = branch.get("type") == "object" and "properties" not in branch
                assert not free, f"{name}.{member} is a free-form dictionary"
                assert branch.get("additionalProperties") in (None, False), (name, member)


def test_the_new_paths_are_documented_and_nothing_else_is_asked_for(api: ContractClient) -> None:
    paths = api.document["paths"]
    mine = {path: sorted(ops) for path, ops in paths.items() if "variant" in path}

    assert mine == {
        "/api/v1/datasets/{dataset_id}/variants": ["get", "post"],
        "/api/v1/variant-jobs/{job_id}": ["get"],
        "/api/v1/variant-groupings/{grouping_id}": ["get"],
        "/api/v1/variant-groupings/{grouping_id}/activities": ["get"],
        "/api/v1/variant-groupings/{grouping_id}/variants": ["get"],
        "/api/v1/variant-groupings/{grouping_id}/variants/{number}": ["get"],
        "/api/v1/variant-groupings/{grouping_id}/variants/{number}/steps": ["get"],
        "/api/v1/variant-groupings/{grouping_id}/cases": ["get"],
        "/api/v1/variant-groupings/{grouping_id}/comparisons": ["get", "post"],
        "/api/v1/variant-comparisons/{comparison_id}": ["get"],
        "/api/v1/variant-comparisons/{comparison_id}/variants": ["get"],
        "/api/v1/variant-comparisons/{comparison_id}/cases": ["get"],
        "/api/v1/variant-groupings/{grouping_id}/clusterings": ["get", "post"],
        "/api/v1/variant-clusterings/{clustering_id}": ["get"],
        "/api/v1/variant-clusterings/{clustering_id}/clusters": ["get"],
        "/api/v1/variant-clusterings/{clustering_id}/members": ["get"],
        "/api/v1/variant-clusterings/{clustering_id}/excluded": ["get"],
        "/api/v1/variant-groupings/{grouping_id}/variants/{number}/difference": ["get"],
    }
    clusterings = paths["/api/v1/variant-groupings/{grouping_id}/clusterings"]["post"]
    assert "requestBody" not in clusterings  # the budgets come from the settings
    post = paths["/api/v1/datasets/{dataset_id}/variants"]["post"]
    assert "requestBody" not in post  # there is one configuration
    post = paths["/api/v1/variant-groupings/{grouping_id}/comparisons"]["post"]
    for refused_time in ("second 60", "24:00", "1 to 9999", "six fractional"):
        assert refused_time in post["description"]


def test_times_are_exact_to_the_microsecond() -> None:
    assert utc(0) == datetime(1970, 1, 1, tzinfo=UTC)
    assert utc(1_772_323_200_000_001) == datetime(2026, 3, 1, 0, 0, 0, 1, tzinfo=UTC)
    assert utc(-1) == datetime(1969, 12, 31, 23, 59, 59, 999999, tzinfo=UTC)


# --- filters and comparisons (ADR-0041) ----------------------------------------------------


@contextmanager
def api_with(settings: Settings, queue: InlineVariantQueue) -> Iterator[ContractClient]:
    app = create_app(settings)
    app.dependency_overrides[get_variants_queue] = lambda: queue
    with TestClient(app) as client:
        yield ContractClient(client)


def request_compare(api: ContractClient, grouping_id: str, a: Any, b: Any) -> Any:
    url = COMPARISONS.format(grouping_id=grouping_id)
    return api.call("POST", COMPARISONS, url, json={"a": a, "b": b})


def compared(api: ContractClient, grouping_id: str, a: Any, b: Any) -> str:
    """The ID of a comparison, requested and computed."""
    response = request_compare(api, grouping_id, a, b)
    assert response.status_code in (200, 202), response.text
    job = response.json()
    assert job["status"] == "completed", job
    return str(job["outcome_id"])


def in_address(given: dict[str, Any]) -> dict[str, Any]:
    """A filter of a request body as the query parameters of a ``GET``."""
    rest = {name: value for name, value in given.items() if name != "period"}
    return {**(given.get("period") or {}), **rest}


def reconcile_filtered(api: ContractClient, grouping_id: str, given: dict[str, Any]) -> None:
    """Every number of a filtered ranking against the list behind it."""
    params = in_address(given)
    whole = {
        i["variant"]["number"]: i
        for i in pages(api, RANKING, grouping_id=grouping_id, params={"limit": 100})
    }
    first = get(api, RANKING, grouping_id=grouping_id, params={**params, "limit": 1})
    items = pages(api, RANKING, grouping_id=grouping_id, params={**params, "limit": 7})
    totals = first["totals"]
    selected = totals["selected"]

    def listed(**more: Any) -> list[Any]:
        query = {**params, **more, "limit": 500}
        return pages(api, CASES, grouping_id=grouping_id, params=query)

    everything = listed()
    assert Counter(c["outcome"] for c in everything) == Counter(
        {
            outcome: totals[outcome]
            for outcome in ("selected", "borderline", "without_steps", "out")
            if totals[outcome]
        }
    )
    for outcome in ("selected", "borderline", "without_steps", "out"):
        assert listed(outcome=outcome) == [c for c in everything if c["outcome"] == outcome]
    assert len(listed(outcome="selected", order_dependent=True)) == totals["order_dependent"]
    assert sum(i["cases"] for i in items) == selected
    assert sum(i["order_dependent_cases"] for i in items) == totals["order_dependent"]
    assert len(items) == first["variants"]
    assert [i["position"] for i in items] == list(range(1, len(items) + 1))
    order = [(-i["cases"], i["variant"]["number"]) for i in items]
    assert order == sorted(order)
    covered, needed = 0, 0
    for item in items:
        assert item["rank"] == 1 + sum(other["cases"] > item["cases"] for other in items)
        assert item["tied"] == (sum(o["cases"] == item["cases"] for o in items) > 1)
        # The reference to the variant keeps the places of the whole grouping.
        assert item["variant"] == whole[item["variant"]["number"]]["variant"]
        of_row = listed(variant=item["variant"]["number"], outcome="selected")
        assert len(of_row) == item["cases"]
        assert sum(c["order_dependent"] for c in of_row) == item["order_dependent_cases"]
        if covered * 100 < selected * 80:
            covered, needed = covered + item["cases"], needed + 1
    assert first["variants_for_80_percent"] == needed


def reconcile_comparison(api: ContractClient, comparison_id: str) -> dict[str, Any]:
    """Every number of a comparison against the list behind it (G1-8)."""
    found = get(api, COMPARISON, comparison_id=comparison_id)
    items = pages(api, ITEMS, comparison_id=comparison_id, params={"limit": 100})
    assert [i["place"] for i in items] == list(range(1, len(items) + 1))

    def listed(side: str, **more: Any) -> list[Any]:
        params = {"side": side, **more, "limit": 500}
        cases = pages(api, COMPARED_CASES, comparison_id=comparison_id, params=params)
        ids = [c["case_id"] for c in cases]
        assert ids == byte_sorted(ids)
        return cases

    selected: dict[str, list[Any]] = {}
    for side in ("a", "b"):
        totals = found[f"totals_{side}"]
        selected[side] = listed(side)
        assert len(selected[side]) == totals["selected"]
        assert totals["selected"] == sum(i[f"{side}_cases"] for i in items)
        assert totals["selected"] == sum(c[f"{side}_cases"] for c in found["classes"])
        assert len(listed(side, order_dependent=True)) == totals["order_dependent"]
        assert totals["order_dependent"] == sum(i[f"{side}_order_dependent"] for i in items)
        for outcome in ("borderline", "without_steps", "out"):
            assert len(listed(f"{outcome}_{side}")) == totals[outcome]
    ids_a, ids_b = ({c["case_id"] for c in selected[side]} for side in ("a", "b"))
    assert [c["case_id"] for c in listed("both")] == byte_sorted(list(ids_a & ids_b))
    assert found["both"] == len(ids_a & ids_b)
    assert len(listed("neither")) == found["neither"]
    cases_a = sum(found["totals_a"][k] for k in ("selected", "borderline", "without_steps", "out"))
    assert cases_a == len(ids_a | ids_b) + found["neither"]

    for item in items:
        number = item["variant"]["number"]
        for side in ("a", "b"):
            of_row = listed(side, variant=number)
            assert of_row == [c for c in selected[side] if c["variant_number"] == number]
            assert len(of_row) == item[f"{side}_cases"]
            # A side without a case of the variant has nothing for this to narrow.
            dependent = listed(side, variant=number, order_dependent=True) if of_row else []
            assert len(dependent) == item[f"{side}_order_dependent"]
        assert (item["could_be"] is not None) == (item["change"] == "undetermined")

    def totals_of(rows: list[Any]) -> dict[str, int]:
        return {
            "variants": len(rows),
            "a_cases": sum(i["a_cases"] for i in rows),
            "b_cases": sum(i["b_cases"] for i in rows),
        }

    assert [c["change"] for c in found["classes"]] == list(comparison_engine.CHANGES)
    for totals in found["classes"]:
        of_class = [i for i in items if i["change"] == totals["change"]]
        assert totals == {"change": totals["change"], **totals_of(of_class)}
        params = {"change": totals["change"], "limit": 100}
        assert pages(api, ITEMS, comparison_id=comparison_id, params=params) == of_class
    unsure = pages(api, ITEMS, comparison_id=comparison_id, params={"unsure": True, "limit": 100})
    certain = pages(
        api,
        ITEMS,
        comparison_id=comparison_id,
        params={"change": "common", "unsure": False, "limit": 100},
    )
    assert found["common_unsure"] == totals_of(unsure)
    common = [i for i in items if i["change"] == "common"]
    assert sorted(i["place"] for i in unsure + certain) == [i["place"] for i in common]

    # The largest share, worked out again: whole numbers, the first row and side A among equals.
    largest: tuple[int, int] | None = None
    for item in items:
        for side in ("a", "b"):
            total = found[f"totals_{side}"]["selected"]
            cases = item[f"{side}_cases"]
            if total and (largest is None or cases * largest[1] > largest[0] * total):
                largest = (cases, total)
    assert found["largest_share"] == (
        None if largest is None else {"cases": largest[0], "selected": largest[1]}
    )
    return {"comparison": found, "items": items}


COMPARED = [
    name
    for name in EXPECTED
    if "comparisons" in json.loads((FIXTURES / name / "expected.json").read_text())
]


def test_every_comparison_of_the_fixtures_is_served_as_worked_out_by_hand(
    ingestion_settings: Settings,
    api: ContractClient,
    import_dataset: Callable[..., uuid.UUID],  # noqa: F811
    variant_queue: InlineVariantQueue,
) -> None:
    assert COMPARED == [
        "common-by-order",
        "comparisons",
        "could-be-several",
        "first-candidate-fails",
        "one-order-one-form",
        "two-candidates",
        "undetermined-per-case",
    ]
    wanted: dict[int, list[tuple[str, str, dict[str, Any]]]] = {}
    for name in COMPARED:
        grouping_id = grouped(api, import_fixture(import_dataset, name))
        expected = json.loads((FIXTURES / name / "expected.json").read_text())
        for want in expected["comparisons"]:
            wanted.setdefault(want["max_steps"], []).append((name, grouping_id, want))

    for max_steps, cases in wanted.items():
        # The limit is a setting, and part of a result's identity.
        settings = ingestion_settings.model_copy(
            update={"variants_comparison_max_steps": max_steps}
        )
        with api_with(settings, variant_queue) as client:
            reconciled: set[str] = set()
            for name, grouping_id, want in cases:
                comparison_id = compared(client, grouping_id, want["a"], want["b"])
                # Every number against its list costs some forty requests, so it is done for
                # one comparison per limit of two fixtures; the others are read and compared.
                if name in reconciled or name not in ("common-by-order", "comparisons"):
                    seen = {
                        "comparison": get(client, COMPARISON, comparison_id=comparison_id),
                        "items": pages(client, ITEMS, comparison_id=comparison_id),
                    }
                else:
                    reconciled.add(name)
                    seen = reconcile_comparison(client, comparison_id)
                found, where = seen["comparison"], (name, max_steps, want["a"], want["b"])
                totals = (found["totals_a"], found["totals_b"])
                for member in ("selected", "borderline", "without_steps", "order_dependent"):
                    assert [side[member] for side in totals] == want[member], (where, member)
                for member in ("both", "neither", "limit_reached"):
                    assert found[member] == want[member], (where, member)
                for member in ("reads_as_change", "common_unsure"):
                    assert found[member] == want.get(member, found[member]), (where, member)
                assert found["max_steps"] == max_steps
                assert found["compared_steps"] <= max_steps
                assert [
                    {
                        "number": i["variant"]["number"],
                        "change": i["change"],
                        "a": i["a_cases"],
                        "b": i["b_cases"],
                        "a_order_dependent": i["a_order_dependent"],
                        "b_order_dependent": i["b_order_dependent"],
                        "could_be": i["could_be"] and i["could_be"]["number"],
                        "unsure": i["unsure"],
                    }
                    for i in seen["items"]
                ] == want["items"], where


def test_the_filter_fixture_gives_the_outcomes_worked_out_by_hand(
    api: ContractClient,
    import_dataset: Callable[..., uuid.UUID],  # noqa: F811
    sync_engine: Engine,
) -> None:
    grouping_id = grouped(api, import_fixture(import_dataset, "filters"))
    wanted = json.loads((FIXTURES / "filters" / "expected.json").read_text())["filters"]
    for want in wanted:
        given, params = want["given"], in_address(want["given"])
        ranking = get(api, RANKING, grouping_id=grouping_id, params=params)
        for outcome in ("selected", "borderline", "without_steps", "out"):
            listed = pages(
                api, CASES, grouping_id=grouping_id, params={**params, "outcome": outcome}
            )
            assert [c["case_id"] for c in listed] == want[outcome], (given, outcome)
            assert ranking["totals"][outcome] == len(want[outcome]), (given, outcome)
        reconcile_filtered(api, grouping_id, given)

        # The stored form of the same filter is the canonical one of the fixture.
        comparison_id = compared(api, grouping_id, given, {})
        with Session(sync_engine) as session:
            stored = session.get(VariantComparison, uuid.UUID(comparison_id))
            assert stored is not None
            assert canonical_json(stored.filter_a).decode() == want["canonical"]
        view = get(api, COMPARISON, comparison_id=comparison_id)["a"]
        assert view == ranking["filter"]
        canonical = json.loads(want["canonical"])
        assert (view["starts_with"], view["ends_with"], view["version"]) == (
            canonical["starts_with"],
            canonical["ends_with"],
            1,
        )
        ends = canonical["period"] and [
            None if end is None else utc(end)
            for end in (canonical["period"]["from_us"], canonical["period"]["to_us"])
        ]
        assert ends == (
            view["period"]
            and [
                None if end is None else datetime.fromisoformat(end)
                for end in (view["period"]["from"], view["period"]["to"])
            ]
        )


def test_periods_are_exact_to_the_microsecond_and_two_spellings_share_one_result(
    api: ContractClient,
    import_dataset: Callable[..., uuid.UUID],  # noqa: F811
    variant_queue: InlineVariantQueue,
) -> None:
    grouping_id = grouped(api, import_fixture(import_dataset, "filters"))

    def selected(**params: str) -> list[str]:
        query = {**params, "outcome": "selected"}
        return [c["case_id"] for c in pages(api, CASES, grouping_id=grouping_id, params=query)]

    # F3 starts a microsecond before the day, and F1 exactly at its beginning.
    midnight, before = "2026-03-02T00:00:00Z", "2026-03-01T23:59:59.999999Z"
    after_midnight = "2026-03-02T00:00:00.000001Z"
    assert selected(to=before) == []
    assert selected(to=midnight) == ["F3"]
    assert selected(to=after_midnight) == ["F1", "F3"]
    assert "F3" not in selected(**{"from": midnight})
    assert {"F1", "F3"} <= set(selected(**{"from": before}))
    assert "F1" not in selected(**{"from": after_midnight})
    # An offset names the same instant, on either side of UTC.
    for spelled in ("2026-03-02T01:00:00+01:00", "2026-03-01T19:00:00-05:00"):
        assert selected(**{"from": spelled}) == selected(**{"from": midnight})

    one = request_compare(
        api,
        grouping_id,
        {
            "period": {"from": "2026-03-02T01:00:00+01:00", "to": "2026-03-03T00:00:00Z"},
            "ends_with": ["Close", "Archive", "Close"],
        },
        {},
    )
    other = request_compare(
        api,
        grouping_id,
        {
            "ends_with": ["Archive", "Close"],
            "period": {"to": "2026-03-02T19:00:00-05:00", "from": "2026-03-02t00:00:00.000000z"},
        },
        {"period": {"from": None, "to": None}, "starts_with": None},
    )
    assert (one.status_code, other.status_code) == (202, 200)
    assert other.json() == one.json()
    assert len(variant_queue.sent) == 2  # the grouping, and one comparison
    listed = pages(api, COMPARISONS, grouping_id=grouping_id, params={"limit": 1})
    assert [c["id"] for c in listed] == [one.json()["outcome_id"]]
    assert listed[0]["a"] == one.json()["input"]["a"]
    later = compared(
        api,
        grouping_id,
        {"period": {"from": after_midnight}, "ends_with": ["Archive", "Close"]},
        {},
    )
    assert later != one.json()["outcome_id"]
    newest_first = pages(api, COMPARISONS, grouping_id=grouping_id, params={"limit": 1})
    assert [c["id"] for c in newest_first] == [later, one.json()["outcome_id"]]


def test_a_filtered_ranking_is_the_one_worked_out_by_hand_and_its_cursors_are_its_own(
    api: ContractClient,
    import_dataset: Callable[..., uuid.UUID],  # noqa: F811
) -> None:
    grouping_id = grouped(api, import_fixture(import_dataset, "comparisons"))
    day = {"from": "2026-03-02T00:00:00Z", "to": "2026-03-03T00:00:00Z"}

    ranking = get(api, RANKING, grouping_id=grouping_id, params=day)

    # A1 to A5 start on that day: two follow variant 3, and one each follows 2, 4 and 5.
    assert ranking["totals"] == {
        "selected": 5,
        "borderline": 0,
        "without_steps": 0,
        "out": 6,
        "order_dependent": 2,
    }
    assert [
        (
            i["variant"]["number"],
            i["variant"]["position"],
            i["variant"]["cases"],
            i["position"],
            i["rank"],
            i["tied"],
            i["cases"],
            i["order_dependent_cases"],
        )
        for i in ranking["items"]
    ] == [
        (3, 1, 3, 1, 1, False, 2, 0),
        (2, 4, 1, 2, 2, True, 1, 1),
        (4, 5, 1, 3, 2, True, 1, 0),
        (5, 6, 1, 4, 2, True, 1, 1),
    ]
    assert (ranking["variants"], ranking["variants_for_80_percent"]) == (4, 3)
    assert ranking["filter"] == {
        "period": {"from": day["from"], "to": day["to"]},
        "starts_with": None,
        "ends_with": None,
        "version": 1,
    }
    paged = pages(api, RANKING, grouping_id=grouping_id, params={**day, "limit": 1})
    assert paged == ranking["items"]
    nothing = get(api, RANKING, grouping_id=grouping_id, params={"from": "2030-01-01T00:00:00Z"})
    assert (nothing["items"], nothing["variants"], nothing["variants_for_80_percent"]) == ([], 0, 0)
    assert (nothing["totals"]["selected"], nothing["totals"]["out"]) == (0, 11)

    a = compared(api, grouping_id, {"period": day}, {})
    filtered = get(api, RANKING, grouping_id=grouping_id, params={**day, "limit": 1})
    unfiltered = get(api, RANKING, grouping_id=grouping_id, params={"limit": 1})
    cases = get(api, CASES, grouping_id=grouping_id, params={**day, "limit": 1})
    items = get(api, ITEMS, comparison_id=a, params={"limit": 1})
    side = get(api, COMPARED_CASES, comparison_id=a, params={"side": "a", "limit": 1})
    wrong: list[tuple[str, dict[str, Any], dict[str, Any], dict[str, Any]]] = [
        (RANKING, {"grouping_id": grouping_id}, {}, filtered),
        (RANKING, {"grouping_id": grouping_id}, day, unfiltered),
        (RANKING, {"grouping_id": grouping_id}, {"from": day["from"]}, filtered),
        (CASES, {"grouping_id": grouping_id}, {}, cases),
        (CASES, {"grouping_id": grouping_id}, {**day, "outcome": "out"}, cases),
        (ITEMS, {"comparison_id": a}, {"change": "common"}, items),
        (ITEMS, {"comparison_id": a}, {"unsure": False}, items),
        (COMPARED_CASES, {"comparison_id": a}, {"side": "b"}, side),
    ]
    for template, values, params, page in wrong:
        query = {**params, "cursor": page["next_cursor"]}
        problem = refused(api, template, 400, params=query, **values)
        assert problem["type"] == "urn:pulse:problem:cursor-mismatch", (template, params)


def coarse_log(tmp_path: Path, clock: str) -> Path:
    """``itsm-small`` as a system with a coarser clock would have exported it."""
    # How many characters of "2026-01-05T08:02:54+00:00" the clock records; the rest is zero.
    kept = {"second": 19, "hour": 13, "date": 10}[clock]
    with (SYNTHETIC / "itsm-small" / "events.csv").open(newline="", encoding="utf-8") as source:
        events = list(csv.DictReader(source))
    path = tmp_path / f"{clock}.csv"
    with path.open("w", newline="", encoding="utf-8") as target:
        writer = csv.DictWriter(target, fieldnames=list(events[0]))
        writer.writeheader()
        for event in events:
            moment = event["timestamp"]
            zeroed = "0000-00-00T00:00:00"[kept:]
            writer.writerow({**event, "timestamp": moment[:kept] + zeroed + moment[19:]})
    return path


def test_every_count_of_a_comparison_equals_its_list_with_coarse_clocks(
    api: ContractClient,
    import_dataset: Callable[..., uuid.UUID],  # noqa: F811
    tmp_path: Path,
) -> None:
    """G1-8: classes add up to the selected cases, and certain and unsure common variants to all
    common ones, with times to the second, by the hour and with dates only."""
    ends = ["Close", "Resolve"]
    split = "2026-01-06T00:00:00Z"
    first = {"period": {"to": split}, "ends_with": ends}
    second = {"period": {"from": split}, "ends_with": ends}
    order_dependent, unsure = {}, {}
    for clock in ("second", "hour", "date"):
        path = coarse_log(tmp_path, clock)
        grouping_id = grouped(api, import_dataset(path, clock, LIFECYCLE_MAPPING))
        seen = reconcile_comparison(api, compared(api, grouping_id, first, second))
        found = seen["comparison"]
        assert found["reads_as_change"] is True
        assert found["totals_a"]["selected"] > 0
        assert found["totals_b"]["selected"] > 0
        order_dependent[clock] = get(api, GROUPING, grouping_id=grouping_id)[
            "order_dependent_cases"
        ]
        unsure[clock] = found["common_unsure"]["variants"]
    reconcile_filtered(api, grouping_id, first)  # with dates only, where the most is borderline
    assert order_dependent["second"] < order_dependent["date"]
    assert unsure["date"] > 0  # common through order alone, kept apart


def _copy_of_the_grouping(engine: Engine, grouping_id: str, version: str) -> str:
    """The same grouping stored again as another version would, with every case a day later."""
    copy = str(uuid.uuid4())
    statements = (
        "INSERT INTO variant_grouping (id, dataset_id, cache_key, dataset_fingerprint, checksum, "
        "algorithm, algorithm_version, schema_version, config, events, steps, other_events, "
        "cases, cases_with_steps, cases_with_other_events, order_dependent_cases, variants, "
        "activities, library_versions) "
        "SELECT CAST(:copy AS uuid), dataset_id, :key, dataset_fingerprint, checksum, algorithm, "
        ":version, schema_version, config, events, steps, other_events, cases, cases_with_steps, "
        "cases_with_other_events, order_dependent_cases, variants, activities, library_versions "
        "FROM variant_grouping WHERE id = :id",
        "INSERT INTO variant_activity SELECT CAST(:copy AS uuid), number, activity, steps, "
        "other_events FROM variant_activity WHERE grouping_id = :id",
        "INSERT INTO variant SELECT CAST(:copy AS uuid), number, position, rank, tied, cases, "
        "order_dependent_cases, step_count, first_activity, last_activity, steps "
        "FROM variant WHERE grouping_id = :id",
        "INSERT INTO variant_case SELECT CAST(:copy AS uuid), case_id, variant_number, "
        "started_us + 86400000000, ended_us + 86400000000, other_events, instants "
        "FROM variant_case WHERE grouping_id = :id",
    )
    values = {"copy": copy, "id": grouping_id, "version": version, "key": version.ljust(64, "0")}
    with engine.begin() as connection:
        for statement in statements:
            connection.execute(text(statement), values)
    return copy


def _all_of(api: ContractClient, comparison_id: str) -> dict[str, Any]:
    return {
        "comparison": get(api, COMPARISON, comparison_id=comparison_id),
        "items": pages(api, ITEMS, comparison_id=comparison_id),
        "cases": {
            side: pages(api, COMPARED_CASES, comparison_id=comparison_id, params={"side": side})
            for side in ("a", "b", "both", "neither", "borderline_a", "out_b")
        },
    }


def test_a_stored_comparison_opens_unchanged_beside_newer_versions(
    api: ContractClient,
    import_dataset: Callable[..., uuid.UUID],  # noqa: F811
    sync_engine: Engine,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """AC-4: a second grouping version and a second comparison version are stored beside it."""
    dataset = import_fixture(import_dataset, "comparisons")
    grouping_id = grouped(api, dataset)
    a = {"period": {"to": "2026-03-03T00:00:00Z"}, "ends_with": ["Close"]}
    b = {"period": {"from": "2026-03-03T00:00:00Z"}}
    old = compared(api, grouping_id, a, b)
    before = _all_of(api, old)

    newer = _copy_of_the_grouping(sync_engine, grouping_id, "2.0.0")
    refusal = request_compare(api, newer, a, b)
    assert refusal.status_code == 409
    assert refusal.json()["type"] == "urn:pulse:problem:grouping-not-supported"
    assert _all_of(api, old) == before

    monkeypatch.setattr(comparison_engine, "ALGORITHM_VERSION", "2.0.0")
    monkeypatch.setattr(ComparisonComputation, "algorithm_version", "2.0.0")
    new = compared(api, grouping_id, a, b)

    assert new != old
    after = _all_of(api, old)
    assert after["comparison"].pop("current") is False  # no longer what this code computes
    assert before["comparison"].pop("current") is True
    assert after == before
    listed = get(api, COMPARISONS, grouping_id=grouping_id)["items"]
    assert [c["id"] for c in listed] == [new, old]
    assert get(api, COMPARISON, comparison_id=new)["algorithm_version"] == "2.0.0"


def test_a_refused_filter_names_a_rule_or_a_count_and_never_what_was_submitted(
    api: ContractClient,
    import_dataset: Callable[..., uuid.UUID],  # noqa: F811
) -> None:
    grouping_id = grouped(api, import_fixture(import_dataset, "filters"))
    good = "2026-03-02T00:00:00Z"
    periods = [
        {"from": good, "to": good},
        {"from": "2026-03-03T00:00:00Z", "to": good},
        {"from": "2026-03-02T00:00:00"},
        {"from": "2026-03-02T00:00:00.0000001Z"},
        {"to": "2026-03-02T00:00:60Z"},
        {"to": "2026-03-02T24:00:00Z"},
        {"from": "0001-01-01T00:00:00+01:00"},
        {"to": "9999-12-31T23:59:59-01:00"},
        {"from": "secret-value"},
    ]
    for period in periods:
        for problem in (
            refused(api, RANKING, 422, grouping_id=grouping_id, params=period),
            refused(api, CASES, 422, grouping_id=grouping_id, params=period),
            request_compare(api, grouping_id, {}, {"period": period}).json(),
        ):
            assert problem["type"] == "urn:pulse:problem:invalid-case-filter", period
            assert not any(value in problem["detail"] for value in period.values())
    for twice in ({"from": [good, good]}, {"to": [good, good]}):
        problem = refused(api, RANKING, 422, grouping_id=grouping_id, params=twice)
        assert problem["type"] == "urn:pulse:problem:invalid-case-filter"
    problem = refused(api, CASES, 422, grouping_id=grouping_id, params={"outcome": "out"})
    assert problem["type"] == "urn:pulse:problem:invalid-case-filter"

    # "Wait" is in the log and never completes; the others are not in it at all.
    names = ["secret-one", "Wait", "Open", "secret\x00two"]
    for problem in (
        refused(api, RANKING, 422, grouping_id=grouping_id, params={"starts_with": names}),
        refused(api, CASES, 422, grouping_id=grouping_id, params={"ends_with": names}),
        request_compare(api, grouping_id, {"starts_with": names}, {"ends_with": names}).json(),
    ):
        assert problem["type"] == "urn:pulse:problem:unknown-activity"
        assert problem["detail"].startswith("3 of the activity names")
        assert "secret" not in json.dumps(problem)

    too_many = [f"secret-{number}" for number in range(51)]
    for filled in ({"starts_with": too_many}, {"ends_with": too_many}):
        problem = refused(api, RANKING, 422, grouping_id=grouping_id, params=filled)
        assert "secret" not in json.dumps(problem)
        # The limit of 50 names, not the refusal of names that the log does not have (S-5).
        assert [e["code"] for e in problem["errors"]] == ["too_long"], problem
        response = request_compare(api, grouping_id, filled, {})
        assert response.status_code == 422
        assert [e["code"] for e in response.json()["errors"]] == ["too_long"], response.text
    bodies: tuple[dict[str, object], ...] = (
        {"starts_with": too_many},
        {"starts_with": []},
        {"ends_with": ["x" * 4097]},
        {"secret_part": 1},
        {"period": {"from": good, "until": good}},
    )
    for body in bodies:
        response = request_compare(api, grouping_id, body, {})
        assert response.status_code == 422, body
        assert "secret-0" not in response.text
    url = COMPARISONS.format(grouping_id=grouping_id)
    assert api.call("POST", COMPARISONS, url, json={"a": {}}).status_code == 422

    nothing = uuid.uuid4()
    assert request_compare(api, str(nothing), {}, {}).status_code == 404
    refused(api, COMPARISONS, 404, grouping_id=nothing)
    comparison_id = compared(api, grouping_id, {}, {})
    for template, values, params, kind in (
        (COMPARISON, {"comparison_id": nothing}, {}, "variant-comparison-not-found"),
        (ITEMS, {"comparison_id": nothing}, {}, "variant-comparison-not-found"),
        (COMPARED_CASES, {"comparison_id": nothing}, {"side": "a"}, "variant-comparison-not-found"),
        (
            COMPARED_CASES,
            {"comparison_id": comparison_id},
            {"side": "a", "variant": 99},
            "variant-not-found",
        ),
    ):
        problem = refused(api, template, 404, params=params, **values)
        assert problem["type"] == f"urn:pulse:problem:{kind}"
    refused(api, COMPARED_CASES, 422, comparison_id=comparison_id)  # a side is required


@pytest.mark.parametrize(
    "body", [rb'{"a":{},"b":{},"\ud800":1}', rb'{"a":{"\ud800":1},"b":{}}'], ids=["top", "side"]
)
def test_an_unknown_member_named_with_a_lone_surrogate_is_refused(
    ingestion_settings: Settings, body: bytes
) -> None:
    app = create_app(ingestion_settings)
    app.dependency_overrides[get_variants_queue] = RecordingQueue
    with TestClient(app, raise_server_exceptions=False) as client:
        response = client.post(
            COMPARISONS.format(grouping_id=uuid.uuid4()),
            content=body,
            headers={"content-type": "application/json"},
        )
    assert response.status_code == 422, (response.status_code, response.text)


def _pending_comparison(settings: Settings, grouping_id: str, last: str = "Close") -> uuid.UUID:
    """A comparison job that nothing has run; B keeps the cases that end with ``last``."""

    async def run() -> uuid.UUID:
        engine = create_async_engine(settings)
        try:
            async with create_sessionmaker(engine)() as session:
                job, _ = await service.request_comparison(
                    session,
                    settings,
                    RecordingQueue(),
                    uuid.UUID(grouping_id),
                    CaseFilter(),
                    CaseFilter(ends_with=(last,)),
                )
                return job.id
        finally:
            await engine.dispose()

    return asyncio.run(run())


def _comparisons_stored(engine: Engine) -> tuple[int, int]:
    with Session(engine) as session:
        comparisons, items = (
            int(session.scalar(select(func.count()).select_from(table)) or 0)
            for table in (VariantComparison, VariantComparisonItem)
        )
    return comparisons, items


def test_a_comparison_job_that_cannot_run_or_must_not_be_stored_fails_with_a_stable_code(
    ingestion_settings: Settings,
    api: ContractClient,
    tiny: uuid.UUID,
    sync_engine: Engine,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    grouping_id = grouped(api, tiny)
    older = _copy_of_the_grouping(sync_engine, grouping_id, "0.9.0")

    def outcome_of(**changes: Any) -> tuple[Outcome, str | None]:
        job_id = _pending_comparison(ingestion_settings, grouping_id)
        if changes:
            with sync_engine.begin() as connection:
                connection.execute(
                    update(VariantJob).where(VariantJob.id == job_id).values(**changes)
                )
        outcome = VariantPipeline(sync_engine, ingestion_settings).run(job_id)
        job = _job(sync_engine, job_id)
        assert job is not None
        return outcome, job.error_code

    other_limit = {"a": CaseFilter().canonical(), "b": CaseFilter().canonical(), "max_steps": 7}
    for changes, code in (
        ({"grouping_id": uuid.UUID(older)}, "algorithm_version_mismatch"),
        ({"grouping_id": uuid.uuid4()}, "grouping_not_found"),
        ({"config": other_limit}, "grouping_changed"),
        ({"algorithm_version": "0.9.0"}, "algorithm_version_mismatch"),
    ):
        assert outcome_of(**changes) == (Outcome.FAILED, code), changes
    assert _comparisons_stored(sync_engine) == (0, 0)

    real = comparison_engine.compare

    def corrupted(*args: Any) -> Any:
        result = real(*args)
        return replace(result, items=result.items.slice(1))

    with monkeypatch.context() as patch:
        patch.setattr(comparison_engine, "compare", corrupted)
        assert outcome_of() == (Outcome.FAILED, "invariant_violation")
    assert _comparisons_stored(sync_engine) == (0, 0)

    assert outcome_of() == (Outcome.COMPLETED, None)
    stored = _comparisons_stored(sync_engine)
    # The same inputs computed again, as by code that gave another answer: nothing is replaced.
    with sync_engine.begin() as connection:
        connection.execute(update(VariantJob).values(status=VariantStatus.FAILED))
    with monkeypatch.context() as patch:
        patch.setattr(ComparisonComputation, "checksum", lambda self, result: "0" * 64)
        assert outcome_of() == (Outcome.FAILED, "internal_error")
    assert _comparisons_stored(sync_engine) == stored


def test_a_deletion_takes_comparisons_along_and_one_during_the_job_stores_nothing(
    ingestion_settings: Settings,
    api: ContractClient,
    tiny: uuid.UUID,
    sync_engine: Engine,
    monkeypatch: pytest.MonkeyPatch,
    import_dataset: Callable[..., uuid.UUID],  # noqa: F811
) -> None:
    compared(api, grouped(api, tiny), {}, {})
    other = import_fixture(import_dataset, "ranking-and-ties")
    job_id = _pending_comparison(ingestion_settings, grouped(api, other), last="C")
    real = comparison_engine.compare

    def deleting(*args: Any) -> Any:
        _delete_dataset(sync_engine, other)
        return real(*args)

    monkeypatch.setattr(comparison_engine, "compare", deleting)
    # The job went with its dataset: the next renewal finds no row, and nothing is stored.
    assert VariantPipeline(sync_engine, ingestion_settings).run(job_id) is Outcome.SKIPPED
    assert _job(sync_engine, job_id) is None
    assert _comparisons_stored(sync_engine)[0] == 1

    _delete_dataset(sync_engine, tiny)

    assert _comparisons_stored(sync_engine) == (0, 0)
    with Session(sync_engine) as session:
        assert session.scalar(select(func.count()).select_from(VariantJob)) == 0


def test_stored_comparisons_are_immutable_and_their_constraints_refuse_wrong_rows(
    api: ContractClient, tiny: uuid.UUID, sync_engine: Engine
) -> None:
    compared(api, grouped(api, tiny), {}, {})
    stored = _comparisons_stored(sync_engine)
    for statement in (
        "UPDATE variant_comparison SET checksum = 'x'",
        "UPDATE variant_comparison_item SET a_cases = a_cases",
    ):
        with pytest.raises(DBAPIError, match="immutable"), sync_engine.begin() as connection:
            connection.execute(text(statement))

    insert = text(
        "INSERT INTO variant_comparison_item SELECT id, CAST(:place AS integer), "
        "CAST(:number AS integer), CAST(:change AS text), 1, 1, 0, 0, "
        "CAST(:could_be AS integer), CAST(:unsure AS boolean) FROM variant_comparison"
    )
    good = {"place": 100, "number": 100, "change": "common", "could_be": None, "unsure": True}
    for wrong, constraint in (
        ({"change": "new", "unsure": False}, "ck_variant_comparison_item_change"),
        ({"could_be": 1}, "ck_variant_comparison_item_could_be"),
        ({"change": "undetermined", "unsure": False}, "ck_variant_comparison_item_could_be"),
        ({"change": "only_in_a"}, "ck_variant_comparison_item_unsure"),
        ({"number": 1}, "uq_variant_comparison_item_variant"),
        ({"place": 1}, "pk_variant_comparison_item"),
    ):
        with pytest.raises(IntegrityError, match=constraint), sync_engine.begin() as connection:
            connection.execute(insert, {**good, **wrong})
    copy = text(
        "INSERT INTO variant_comparison SELECT gen_random_uuid(), grouping_id, cache_key, "
        "checksum, algorithm, algorithm_version, schema_version, filter_a, filter_b, max_steps, "
        "compared_steps, limit_reached, totals, library_versions, created_at "
        "FROM variant_comparison"
    )
    with (
        pytest.raises(IntegrityError, match="uq_variant_comparison_cache_key"),
        sync_engine.begin() as connection,
    ):
        connection.execute(copy)
    assert _comparisons_stored(sync_engine) == stored
    with sync_engine.begin() as connection:  # what the constraints allow
        connection.execute(insert, good)
    assert _comparisons_stored(sync_engine) == (stored[0], stored[1] + 1)


def test_the_recorded_answers_of_comparisons_are_what_the_api_gives(
    api: ContractClient,
    import_dataset: Callable[..., uuid.UUID],  # noqa: F811
) -> None:
    DIFFERING.clear()
    grouping_id = grouped(api, import_fixture(import_dataset, "comparisons"))
    a = {
        "period": {"from": "2026-03-02T00:00:00Z", "to": "2026-03-03T00:00:00Z"},
        "ends_with": ["Close"],
    }
    b = {
        "period": {"from": "2026-03-03T00:00:00Z", "to": "2026-03-04T00:00:00Z"},
        "ends_with": ["Close"],
    }
    job = request_compare(api, grouping_id, a, b).json()
    comparison_id = job["outcome_id"]
    ranking = get(api, RANKING, grouping_id=grouping_id, params={**in_address(a), "limit": 1})
    cases = get(
        api,
        CASES,
        grouping_id=grouping_id,
        params={**in_address(a), "outcome": "borderline"},
    )

    assert_recorded("comparison-job", get(api, JOB, job_id=job["id"]))
    assert_recorded("comparison-list", get(api, COMPARISONS, grouping_id=grouping_id))
    assert_recorded("comparison", get(api, COMPARISON, comparison_id=comparison_id))
    assert_recorded(
        "comparison-items", get(api, ITEMS, comparison_id=comparison_id, params={"limit": 4})
    )
    assert_recorded(
        "comparison-cases",
        get(
            api,
            COMPARED_CASES,
            comparison_id=comparison_id,
            params={"side": "neither", "limit": 2},
        ),
    )
    assert_recorded("ranking-filtered", ranking)
    assert_recorded("cases-filtered", cases)
    assert not DIFFERING, f"not the committed answers: {DIFFERING}; the new ones: {WRITTEN_HERE}"


# States of a comparison that the interface words differently: the fixture and the comparison in
# its expected.json. The last one also has a variant that could be recorded as itself.
RECORDED_STATES = {
    "comparison-unsure": ("common-by-order", 0),
    "comparison-one-side-empty": ("comparisons", 5),
    "comparison-limit-reached": ("comparisons", 2),
    "comparison-not-a-change": ("comparisons", 4),
}


def test_the_recorded_states_of_comparisons_are_what_the_api_gives(
    ingestion_settings: Settings,
    api: ContractClient,
    import_dataset: Callable[..., uuid.UUID],  # noqa: F811
    variant_queue: InlineVariantQueue,
) -> None:
    DIFFERING.clear()
    answers = {}
    groupings = {
        name: grouped(api, import_fixture(import_dataset, name))
        for name in dict.fromkeys(fixture for fixture, _ in RECORDED_STATES.values())
    }
    for state, (fixture, place) in RECORDED_STATES.items():
        expected = json.loads((FIXTURES / fixture / "expected.json").read_text())
        want = expected["comparisons"][place]
        settings = ingestion_settings.model_copy(
            update={"variants_comparison_max_steps": want["max_steps"]}
        )
        with api_with(settings, variant_queue) as client:
            comparison_id = compared(client, groupings[fixture], want["a"], want["b"])
            answers[state] = get(client, COMPARISON, comparison_id=comparison_id)
            answers[f"{state}-items"] = get(client, ITEMS, comparison_id=comparison_id)
        assert_recorded(state, answers[state])
        assert_recorded(f"{state}-items", answers[f"{state}-items"])

    # Each file shows the state that it is named after.
    assert answers["comparison-unsure"]["common_unsure"]["variants"] == 1
    assert answers["comparison-one-side-empty"]["totals_b"]["selected"] == 0
    assert answers["comparison-limit-reached"]["limit_reached"] is True
    assert answers["comparison-not-a-change"]["reads_as_change"] is False
    assert any(
        item["could_be"] and item["could_be"]["number"] == item["variant"]["number"]
        for item in answers["comparison-not-a-change-items"]["items"]
    )
    assert not DIFFERING, f"not the committed answers: {DIFFERING}; the new ones: {WRITTEN_HERE}"


# --- clusters of near-identical variants and differences (ADR-0042) ------------------------

CLUSTERINGS = GROUPING + "/clusterings"
CLUSTERING = "/api/v1/variant-clusterings/{clustering_id}"
CLUSTERS = CLUSTERING + "/clusters"
MEMBERS = CLUSTERING + "/members"
EXCLUDED = CLUSTERING + "/excluded"
DIFFERENCE = ONE_VARIANT + "/difference"

# The sentence of the interface specification (Similar variants, item 3).
GUARANTEE = (
    "Every variant is within 1 step of the first one of its group. Two others in a group can be "
    "up to 2 steps apart."
)
REASONS = ("too_long", "too_rare", "alone")


def request_cluster(api: ContractClient, grouping_id: str) -> Any:
    return api.call("POST", CLUSTERINGS, CLUSTERINGS.format(grouping_id=grouping_id))


def clustered(
    settings: Settings, queue: InlineVariantQueue, grouping_id: str, **budgets: int
) -> str:
    """The ID of a clustering under these budgets, requested and computed."""
    changed = {f"variants_cluster_{name}": value for name, value in budgets.items()}
    with api_with(settings.model_copy(update=changed), queue) as api:
        response = request_cluster(api, grouping_id)
        assert response.status_code in (200, 202), response.text
        job = response.json()
    assert job["status"] == "completed", job
    assert set(job["input"]) == {"a", "b", "max_variants", "max_steps"}
    return str(job["outcome_id"])


def sequences_of(api: ContractClient, grouping_id: str) -> dict[str, dict[str, Any]]:
    """Each variant's ranking row by its sequence written as letters."""
    return {
        "".join(item["variant"]["first_steps"]): item["variant"]
        for item in pages(api, RANKING, grouping_id=grouping_id)
    }


def reconcile_clustering(
    api: ContractClient, clustering_id: str
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Every list of a clustering against its numbers: (the clustering, its members and the
    variants left out, by position as the fixtures name them)."""
    found = get(api, CLUSTERING, clustering_id=clustering_id)
    scope, grouping_id = found["scope"], found["grouping_id"]
    grouping = get(api, GROUPING, grouping_id=grouping_id)
    assert sum(part["variants"] for part in scope.values()) == grouping["variants"]
    assert sum(part["cases"] for part in scope.values()) == grouping["cases_with_steps"]

    ranking = pages(api, RANKING, grouping_id=grouping_id)
    position = {item["variant"]["number"]: item["position"] for item in ranking}
    seen: dict[str, Any] = {}
    for reason in REASONS:
        params = {"reason": reason, "limit": 1}
        left = pages(api, EXCLUDED, clustering_id=clustering_id, params=params)
        assert (len(left), sum(item["cases"] for item in left)) == (
            scope[reason]["variants"],
            scope[reason]["cases"],
        )
        seen[reason] = [item["position"] for item in left]

    members: dict[str, dict[str, list[int]]] = {}
    for max_edits in (1, 2, 3):
        params = {"max_edits": max_edits, "limit": 1}
        first = get(api, CLUSTERS, clustering_id=clustering_id, params=params)
        assert (first["max_edits"], first["max_edits_between_members"]) == (
            max_edits,
            2 * max_edits,
        )
        clusters = pages(api, CLUSTERS, clustering_id=clustering_id, params=params)
        assert first["clusters"] == len(clusters)
        heads = [cluster["representative"]["position"] for cluster in clusters]
        assert heads == sorted(heads)
        assert sum(c["variants"] for c in clusters) == scope["taking_part"]["variants"]
        assert sum(c["cases"] for c in clusters) == scope["taking_part"]["cases"]
        for cluster in clusters:
            head = cluster["representative"]["number"]
            listed = pages(
                api,
                MEMBERS,
                clustering_id=clustering_id,
                params={"max_edits": max_edits, "representative": head, "limit": 1},
            )
            assert len(listed) == cluster["variants"]
            assert sum(m["variant"]["cases"] for m in listed) == cluster["cases"]
            assert listed[0]["variant"]["number"] == head
            order = [(m["distance"], m["variant"]["position"]) for m in listed]
            assert order == sorted(order)
            for member in listed:
                assert member["representative"] == head
                members.setdefault(str(max_edits), {})[str(member["variant"]["position"])] = [
                    position[head],
                    member["distance"],
                ]
    seen["members"] = members
    return found, seen


@pytest.mark.parametrize("name", ["clusters", "all-distinct", "one-left"])
def test_the_cluster_fixtures_are_served_as_worked_out_by_hand(
    name: str,
    ingestion_settings: Settings,
    api: ContractClient,
    variant_queue: InlineVariantQueue,
    import_dataset: Callable[..., uuid.UUID],  # noqa: F811
) -> None:
    fixture = json.loads((FIXTURES / name / "expected.json").read_text())
    grouping_id = grouped(api, import_fixture(import_dataset, name))
    ranking = get(api, RANKING, grouping_id=grouping_id)
    made: dict[str, dict[str, Any]] = {}
    for expected in fixture["clusterings"]:
        budgets = {name_: expected[name_] for name_ in ("max_variants", "max_steps")}
        clustering_id = clustered(ingestion_settings, variant_queue, grouping_id, **budgets)
        found, seen = reconcile_clustering(api, clustering_id)

        assert seen["members"] == expected.get("members", {})
        assert found["unavailable"] == expected.get("unavailable")
        assert found["min_cases"] == expected["min_cases"]
        assert {name_: found[name_] for name_ in budgets} == budgets
        assert found["current"] is True
        for reason in REASONS:
            assert seen[reason] == expected.get(reason, [])
        made[clustering_id] = found
        # A changed budget is another clustering, and leaves the earlier ones as they were.
        for earlier, before in made.items():
            assert get(api, CLUSTERING, clustering_id=earlier) == before
    assert len(made) == len(fixture["clusterings"])
    listed = pages(api, CLUSTERINGS, grouping_id=grouping_id, params={"limit": 1})
    assert [item["id"] for item in listed] == list(reversed(made))
    assert get(api, RANKING, grouping_id=grouping_id) == ranking

    if name == "clusters":
        by_sequence = sequences_of(api, grouping_id)
        compared_pairs = 0
        for source, target, lines in fixture["differences"]:
            if source not in by_sequence or target not in by_sequence:
                continue
            found = get(
                api,
                DIFFERENCE,
                grouping_id=grouping_id,
                number=by_sequence[target]["number"],
                params={"from": by_sequence[source]["number"]},
            )
            written = [
                " ".join(
                    [change["op"]]
                    + [a for a in (change["from_activity"], change["to_activity"]) if a]
                )
                for change in found["changes"]
            ]
            # The fixture writes a kept step once.
            assert [w[: len("keep X")] if w.startswith("keep") else w for w in written] == lines
            assert found["distance"] == sum(not line.startswith("keep") for line in lines)
            assert found["from"] == by_sequence[source]
            assert found["to"] == by_sequence[target]
            compared_pairs += 1
        assert compared_pairs == 4


def log_of(tmp_path: Path, cases: dict[str, list[str]]) -> Path:
    """A log with these steps per case, one second apart."""
    path = tmp_path / "events.csv"
    with path.open("w", newline="", encoding="utf-8") as target:
        writer = csv.writer(target)
        writer.writerow(["case_id", "activity", "timestamp", "lifecycle"])
        for case, steps in cases.items():
            for second, activity in enumerate(steps):
                moment = f"2026-03-02T09:{second // 60:02}:{second % 60:02}+00:00"
                writer.writerow([case, activity, moment, ""])
    return path


def test_a_difference_is_computed_off_the_loop_up_to_the_budget_and_refused_above_it(
    ingestion_settings: Settings,
    api: ContractClient,
    variant_queue: InlineVariantQueue,
    import_dataset: Callable[..., uuid.UUID],  # noqa: F811
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    at_budget = ["A"] * 200
    path = log_of(
        tmp_path,
        {"P": at_budget, "Q": [*at_budget, "A"], "R": [*at_budget[:-1], "B"]},
    )
    grouping_id = grouped(api, import_dataset(path, "long"))
    numbers = {
        (
            v["variant"]["step_count"],
            get(
                api,
                STEPS,
                grouping_id=grouping_id,
                number=v["variant"]["number"],
                params={"limit": 500},
            )["items"][-1]["activity"],
        ): v["variant"]["number"]
        for v in pages(api, RANKING, grouping_id=grouping_id)
    }
    plain, longer, replaced = numbers[200, "A"], numbers[201, "A"], numbers[200, "B"]
    real = engine_difference
    on_a_loop: list[bool] = []

    def watched(*args: Any) -> Any:
        try:
            asyncio.get_running_loop()
            on_a_loop.append(True)
        except RuntimeError:
            on_a_loop.append(False)
        return real(*args)

    monkeypatch.setattr(service, "difference", watched)
    found = get(api, DIFFERENCE, grouping_id=grouping_id, number=replaced, params={"from": plain})
    assert (found["distance"], len(found["changes"])) == (1, 200)
    assert found["changes"][-1] == {
        "op": "replace",
        "from_step": 200,
        "from_activity": "A",
        "to_step": 200,
        "to_activity": "B",
    }
    for source, target in ((plain, longer), (longer, plain)):
        problem = refused(
            api,
            DIFFERENCE,
            422,
            grouping_id=grouping_id,
            number=target,
            params={"from": source},
        )
        assert problem["type"] == "urn:pulse:problem:difference-too-long"
        assert "200" in problem["detail"]
    assert on_a_loop == [False]  # once, in a worker thread: a refused one is never computed

    clustering_id = clustered(ingestion_settings, variant_queue, grouping_id)
    _, seen = reconcile_clustering(api, clustering_id)
    assert len(seen["too_long"]) == 1


def _pending_clustering(settings: Settings, grouping_id: str) -> uuid.UUID:
    async def run() -> uuid.UUID:
        engine = create_async_engine(settings)
        try:
            async with create_sessionmaker(engine)() as session:
                job, _ = await service.request_clustering(
                    session, settings, RecordingQueue(), uuid.UUID(grouping_id)
                )
                return job.id
        finally:
            await engine.dispose()

    return asyncio.run(run())


def _clusterings_stored(engine: Engine) -> tuple[int, int]:
    with Session(engine) as session:
        clusterings, members = (
            int(session.scalar(select(func.count()).select_from(table)) or 0)
            for table in (VariantClustering, VariantClusterMember)
        )
    return clusterings, members


@pytest.fixture
def clusters_grouping(
    api: ContractClient,
    import_dataset: Callable[..., uuid.UUID],  # noqa: F811
) -> str:
    return grouped(api, import_fixture(import_dataset, "clusters"))


def test_the_lease_is_renewed_during_a_computation_longer_than_it(
    ingestion_settings: Settings,
    clusters_grouping: str,
    sync_engine: Engine,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    short = ingestion_settings.model_copy(update={"variants_lease_seconds": 1})
    job_id = _pending_clustering(short, clusters_grouping)
    real = clustering_engine.cluster
    taken: list[object] = []

    def slow(variants: pl.DataFrame, most: int, steps: int, progress: Callable[[], None]) -> Any:
        def step() -> None:
            time.sleep(0.3)
            with sync_engine.begin() as connection:  # another worker tries, and must not get it
                taken.append(claim(connection, job_id, "worker-b", 300))
            progress()

        return real(variants, most, steps, step)

    monkeypatch.setattr(clustering_engine, "cluster", slow)

    assert VariantPipeline(sync_engine, short).run(job_id) is Outcome.COMPLETED
    assert len(taken) == 7  # 2.1 seconds of rows, on a lease of 1
    assert set(taken) == {None}
    job = _job(sync_engine, job_id)
    assert job is not None
    assert job.attempts == 1


def test_the_lease_is_not_renewed_for_every_row(
    ingestion_settings: Settings,
    clusters_grouping: str,
    sync_engine: Engine,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    job_id = _pending_clustering(ingestion_settings, clusters_grouping)
    real = VariantPipeline._heartbeat
    renewals: list[int] = []

    def counted(self: VariantPipeline, job: Any) -> None:
        renewals.append(1)
        real(self, job)

    monkeypatch.setattr(VariantPipeline, "_heartbeat", counted)

    assert VariantPipeline(sync_engine, ingestion_settings).run(job_id) is Outcome.COMPLETED
    # Seven rows in far less than the interval: only the start, the end of the read and the
    # publication's eve renew.
    assert len(renewals) == 3


def test_a_lost_lease_ends_the_computation_and_stores_nothing(
    ingestion_settings: Settings,
    clusters_grouping: str,
    sync_engine: Engine,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    short = ingestion_settings.model_copy(update={"variants_lease_seconds": 1})
    job_id = _pending_clustering(short, clusters_grouping)
    real = clustering_engine.cluster
    rows: list[int] = []

    def stolen(variants: pl.DataFrame, most: int, steps: int, progress: Callable[[], None]) -> Any:
        def step() -> None:
            rows.append(1)
            _steal_the_lease(sync_engine, job_id)
            time.sleep(0.3)  # past the interval, so that this call renews
            progress()

        return real(variants, most, steps, step)

    monkeypatch.setattr(clustering_engine, "cluster", stolen)

    assert VariantPipeline(sync_engine, short).run(job_id) is Outcome.SKIPPED
    assert len(rows) == 1
    assert _clusterings_stored(sync_engine) == (0, 0)


def test_a_clustering_job_that_cannot_run_or_must_not_be_stored_fails_with_a_stable_code(
    ingestion_settings: Settings,
    clusters_grouping: str,
    api: ContractClient,
    sync_engine: Engine,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    older = _copy_of_the_grouping(sync_engine, clusters_grouping, "0.9.0")
    problem = request_cluster(api, older)
    assert problem.status_code == 409
    assert problem.json()["type"] == "urn:pulse:problem:grouping-not-supported"

    def outcome_of(**changes: Any) -> tuple[Outcome, str | None]:
        job_id = _pending_clustering(ingestion_settings, clusters_grouping)
        if changes:
            with sync_engine.begin() as connection:
                connection.execute(
                    update(VariantJob).where(VariantJob.id == job_id).values(**changes)
                )
        outcome = VariantPipeline(sync_engine, ingestion_settings).run(job_id)
        job = _job(sync_engine, job_id)
        assert job is not None
        return outcome, job.error_code

    for changes, code in (
        ({"grouping_id": uuid.UUID(older)}, "algorithm_version_mismatch"),
        ({"grouping_id": uuid.uuid4()}, "grouping_not_found"),
        ({"config": {"max_variants": 7, "max_steps": 7}}, "grouping_changed"),
        ({"algorithm_version": "0.9.0"}, "algorithm_version_mismatch"),
    ):
        assert outcome_of(**changes) == (Outcome.FAILED, code), changes

    real = clustering_engine.cluster

    def corrupted(*args: Any) -> Any:
        result = real(*args)
        return replace(result, members=result.members.slice(1))

    with monkeypatch.context() as patch:
        patch.setattr(clustering_engine, "cluster", corrupted)
        assert outcome_of() == (Outcome.FAILED, "invariant_violation")
    assert _clusterings_stored(sync_engine) == (0, 0)

    assert outcome_of() == (Outcome.COMPLETED, None)
    stored = _clusterings_stored(sync_engine)
    assert stored == (1, 21)  # seven variants, three thresholds
    with sync_engine.begin() as connection:
        connection.execute(update(VariantJob).values(status=VariantStatus.FAILED))
    with monkeypatch.context() as patch:
        patch.setattr(ClusteringComputation, "checksum", lambda self, result: "0" * 64)
        assert outcome_of() == (Outcome.FAILED, "internal_error")
    assert _clusterings_stored(sync_engine) == stored


def test_stored_clusterings_are_immutable_constrained_and_leave_with_the_dataset(
    ingestion_settings: Settings,
    clusters_grouping: str,
    api: ContractClient,
    variant_queue: InlineVariantQueue,
    sync_engine: Engine,
) -> None:
    clustering_id = clustered(ingestion_settings, variant_queue, clusters_grouping)
    for statement in (
        "UPDATE variant_clustering SET min_cases = min_cases",
        "UPDATE variant_cluster_member SET distance = distance",
    ):
        with pytest.raises(DBAPIError, match="immutable"), sync_engine.begin() as connection:
            connection.execute(text(statement))

    insert = text(
        "INSERT INTO variant_cluster_member SELECT id, CAST(:edits AS smallint), "
        "CAST(:number AS integer), CAST(:head AS integer), CAST(:distance AS smallint) "
        "FROM variant_clustering"
    )
    good = {"edits": 1, "number": 100, "head": 1, "distance": 1}
    for wrong, constraint in (
        ({"edits": 0, "head": 100, "distance": 0}, "ck_variant_cluster_member_max_edits"),
        ({"edits": 4}, "ck_variant_cluster_member_max_edits"),
        ({"distance": 2}, "ck_variant_cluster_member_distance"),
        ({"distance": -1}, "ck_variant_cluster_member_distance"),
        ({"distance": 0}, "ck_variant_cluster_member_itself"),
        ({"head": 100}, "ck_variant_cluster_member_itself"),
        ({"number": 1, "head": 2}, "pk_variant_cluster_member"),
    ):
        with pytest.raises(IntegrityError, match=constraint), sync_engine.begin() as connection:
            connection.execute(insert, {**good, **wrong})
    copy = (
        "INSERT INTO variant_clustering SELECT gen_random_uuid(), grouping_id, {key}, checksum, "
        "algorithm, algorithm_version, schema_version, max_variants, max_steps, min_cases, "
        "{unavailable}, scope, library_versions, created_at FROM variant_clustering"
    )
    for key, unavailable, constraint in (
        ("cache_key", "unavailable", "uq_variant_clustering_cache_key"),
        ("'x'", "'none'", "ck_variant_clustering_unavailable"),
    ):
        with pytest.raises(IntegrityError, match=constraint), sync_engine.begin() as connection:
            connection.execute(text(copy.format(key=key, unavailable=unavailable)))

    for template, values in (
        (CLUSTERING, {}),
        (CLUSTERS, {}),
        (MEMBERS, {"params": {"representative": 1}}),
        (EXCLUDED, {"params": {"reason": "alone"}}),
    ):
        problem = refused(api, template, 404, clustering_id=uuid.uuid4(), **values)
        assert problem["type"] == "urn:pulse:problem:variant-clustering-not-found"
    refused(api, MEMBERS, 404, clustering_id=clustering_id, params={"representative": 99})
    refused(api, CLUSTERS, 422, clustering_id=clustering_id, params={"max_edits": 4})
    forged = encode_cursor(
        ["1", 1], scope=cursor_scope("variant-cluster-members/1", clustering_id, 1, 1)
    )
    params = {"representative": 1, "cursor": forged}
    refused(api, MEMBERS, 400, clustering_id=clustering_id, params=params)
    for number, source in ((99, 1), (1, 99)):  # an unknown variant on either side
        problem = refused(
            api,
            DIFFERENCE,
            404,
            grouping_id=clusters_grouping,
            number=number,
            params={"from": source},
        )
        assert problem["type"] == "urn:pulse:problem:variant-not-found"
    itself = get(api, DIFFERENCE, grouping_id=clusters_grouping, number=1, params={"from": 1})
    assert itself["distance"] == 0
    assert {change["op"] for change in itself["changes"]} == {"keep"}
    assert len(itself["changes"]) == itself["from"]["step_count"]
    joined = sequences_of(api, clusters_grouping)["ABC"]["number"]  # a member at 1 edit
    nobody = {"representative": joined, "max_edits": 1}
    assert get(api, MEMBERS, clustering_id=clustering_id, params=nobody) == {
        "items": [],
        "next_cursor": None,
    }

    demo = ingestion_settings.model_copy(update={"mode": Mode.DEMO, "docs_enabled": False})
    with api_with(demo, variant_queue) as demo_api:
        refusal = demo_api.client.post(CLUSTERINGS.format(grouping_id=clusters_grouping))
        assert refusal.json()["type"] == "urn:pulse:problem:demo-read-only"
        assert get(demo_api, CLUSTERS, clustering_id=clustering_id)["items"]

    with sync_engine.begin() as connection:
        connection.execute(text("DELETE FROM dataset"))
    assert _clusterings_stored(sync_engine) == (0, 0)


def test_the_contract_states_the_guarantee_and_claims_no_more(api: ContractClient) -> None:
    paths, schemas = api.document["paths"], api.document["components"]["schemas"]
    described = [
        paths[path][method]["description"]
        for path, method in (
            ("/api/v1/variant-groupings/{grouping_id}/clusterings", "post"),
            (CLUSTERING, "get"),
            (CLUSTERS, "get"),
            (MEMBERS, "get"),
        )
    ]
    described.append(schemas["VariantClusterPage"]["description"])
    for description in described:
        assert GUARANTEE in description
    every = json.dumps(
        [described]
        + [schema for name, schema in schemas.items() if name.startswith("VariantCluster")]
    ).lower()
    for claim_of_more in ("equivalent", "all within", "the same group of"):
        assert claim_of_more not in every
    page = schemas["VariantClusterPage"]
    assert {"max_edits", "max_edits_between_members"} <= set(page["required"])


def test_the_recorded_answers_of_clusters_are_what_the_api_gives(
    ingestion_settings: Settings,
    api: ContractClient,
    variant_queue: InlineVariantQueue,
    clusters_grouping: str,
    import_dataset: Callable[..., uuid.UUID],  # noqa: F811
) -> None:
    DIFFERING.clear()
    job = request_cluster(api, clusters_grouping).json()
    clustering_id = job["outcome_id"]
    assert_recorded("clustering-job", get(api, JOB, job_id=job["id"]))
    assert_recorded("clustering", get(api, CLUSTERING, clustering_id=clustering_id))
    assert_recorded("clusters", get(api, CLUSTERS, clustering_id=clustering_id))
    head = sequences_of(api, clusters_grouping)["ABCD"]["number"]
    params = {"representative": head, "max_edits": 1}
    assert_recorded(
        "cluster-members", get(api, MEMBERS, clustering_id=clustering_id, params=params)
    )
    left = clustered(
        ingestion_settings, variant_queue, clusters_grouping, max_variants=3, max_steps=4
    )
    assert_recorded("clustering-left-out", get(api, CLUSTERING, clustering_id=left))
    for reason in ("too_long", "too_rare"):
        answer = get(api, EXCLUDED, clustering_id=left, params={"reason": reason})
        assert answer["items"], reason
        assert_recorded(f"excluded-{reason.replace('_', '-')}", answer)
    assert_recorded("clustering-list", get(api, CLUSTERINGS, grouping_id=clusters_grouping))
    distinct = grouped(api, import_fixture(import_dataset, "all-distinct"))
    none = clustered(ingestion_settings, variant_queue, distinct, max_variants=2)
    assert_recorded("clustering-unavailable", get(api, CLUSTERING, clustering_id=none))
    numbers = sequences_of(api, clusters_grouping)
    difference = get(
        api,
        DIFFERENCE,
        grouping_id=clusters_grouping,
        number=numbers["ACBD"]["number"],
        params={"from": head},
    )
    assert_recorded("difference", difference)

    # Answers of the ranking pages: nothing to note, order-dependent cases, and no variant.
    plain = grouped(api, import_fixture(import_dataset, "ranking-and-ties"))
    assert_recorded("grouping-plain", get(api, GROUPING, grouping_id=plain))
    empty = get(api, RANKING, grouping_id=plain, params={"from": "2030-01-01T00:00:00Z"})
    assert (empty["items"], empty["totals"]["selected"]) == ([], 0)
    assert_recorded("ranking-empty", empty)
    together = grouped(api, import_fixture(import_dataset, "same-instant"))
    dependent = get(api, RANKING, grouping_id=together, params={"limit": 3})
    first = dependent["items"][0]
    assert first["order_dependent_cases"] > 0
    assert_recorded("ranking-order-dependent", dependent)
    one = get(api, ONE_VARIANT, grouping_id=together, number=first["variant"]["number"])
    assert one["order_dependent_cases"] > 0
    assert_recorded("variant-order-dependent", one)
    assert not DIFFERING, f"not the committed answers: {DIFFERING}; the new ones: {WRITTEN_HERE}"


def test_the_recorded_states_of_clusters_are_what_the_api_gives(
    ingestion_settings: Settings,
    api: ContractClient,
    variant_queue: InlineVariantQueue,
    clusters_grouping: str,
    import_dataset: Callable[..., uuid.UUID],  # noqa: F811
) -> None:
    DIFFERING.clear()
    clustering_id = clustered(ingestion_settings, variant_queue, clusters_grouping)
    numbers = {
        name: found["number"] for name, found in sequences_of(api, clusters_grouping).items()
    }
    answers: dict[str, Any] = {}
    for edits in (2, 3):
        params: dict[str, Any] = {"max_edits": edits}
        answers[f"clusters-{edits}"] = get(
            api, CLUSTERS, clustering_id=clustering_id, params=params
        )
        params["representative"] = numbers["ABCD"]
        answers[f"cluster-members-{edits}"] = get(
            api, MEMBERS, clustering_id=clustering_id, params=params
        )
    # One variant is short enough: nothing to group it with.
    left = grouped(api, import_fixture(import_dataset, "one-left"))
    alone = clustered(ingestion_settings, variant_queue, left, max_steps=1)
    answers["clustering-too-few"] = get(api, CLUSTERING, clustering_id=alone)
    answers["excluded-alone"] = get(api, EXCLUDED, clustering_id=alone, params={"reason": "alone"})
    for state, joined in (("added", "ABCDD"), ("removed", "ABD"), ("removed-last", "ABC")):
        answers[f"difference-{state}"] = get(
            api,
            DIFFERENCE,
            grouping_id=clusters_grouping,
            number=numbers[joined],
            params={"from": numbers["ABCD"]},
        )
    for name, answer in answers.items():
        assert_recorded(name, answer)

    # Each file shows the state that it is named after. Members come by distance, then by rank.
    for edits, distances in ((2, [0, 1, 1, 1, 2]), (3, [0, 1, 1, 1, 2, 2, 3])):
        assert answers[f"clusters-{edits}"]["max_edits"] == edits
        assert answers[f"clusters-{edits}"]["max_edits_between_members"] == 2 * edits
        members = answers[f"cluster-members-{edits}"]["items"]
        assert [member["distance"] for member in members] == distances
    assert answers["clustering-too-few"]["unavailable"] == "too_few_variants"
    assert answers["clustering-too-few"]["scope"]["alone"]["variants"] == 1
    assert len(answers["excluded-alone"]["items"]) == 1
    for state in ("added", "removed", "removed-last"):
        assert answers[f"difference-{state}"]["distance"] == 1
    assert not DIFFERING, f"not the committed answers: {DIFFERING}; the new ones: {WRITTEN_HERE}"
