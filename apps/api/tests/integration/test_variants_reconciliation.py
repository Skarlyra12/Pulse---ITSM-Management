"""AC-5 over the whole phase: every number of the grouping, ranking, comparison and cluster
answers equals the length of the list behind it, and every case's events exist (ADR-0012).

Six logs: ``itsm-small`` with its own times, cut to the hour and to the day, ``o2c-small``,
``onboarding-small`` and the lifecycle fixture ``lifecycle-gaps``. The list checks are those of
``test_variants.py``; this module runs them on every log and adds the walk down to the events.
"""

import uuid
from collections import Counter
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from test_discovery import SYNTHETIC, import_dataset  # noqa: F401
from test_ingestion_api import ContractClient
from test_variants import (  # noqa: F401  # fixtures and list checks shared with variants
    CASES,
    CLUSTERS,
    DIFFERENCE,
    LIFECYCLE_MAPPING,
    MEMBERS,
    InlineVariantQueue,
    api,
    clustered,
    coarse_log,
    compared,
    get,
    grouped,
    pages,
    reconcile,
    reconcile_clustering,
    reconcile_comparison,
    reconcile_filtered,
    variant_queue,
)

from pulse.config import Settings

pytestmark = pytest.mark.integration

EVENTS = "/api/v1/datasets/{dataset_id}/events"

LOGS = [
    "itsm-second",
    "itsm-hour",
    "itsm-date",
    "o2c",
    "onboarding",
    "lifecycle-gaps",
]


def _source(log: str, tmp_path: Path) -> Path:
    if log.startswith("itsm-"):
        return coarse_log(tmp_path, log.removeprefix("itsm-"))
    folder = {
        "o2c": "o2c-small",
        "onboarding": "onboarding-small",
        "lifecycle-gaps": "analytics-fixtures/lifecycle-gaps",
    }[log]
    return SYNTHETIC / folder / "events.csv"


def _events_of_every_case(
    api: ContractClient,  # noqa: F811
    dataset: uuid.UUID,
    grouping: dict[str, Any],
    cases: list[dict[str, Any]],
) -> None:
    """Each case opens onto its events, and the events of all cases are the dataset's."""
    seen: set[str] = set()
    other: Counter[str] = Counter()
    steps = 0
    for case in cases:
        events = pages(
            api, EVENTS, dataset_id=dataset, params={"case_id": case["case_id"], "limit": 200}
        )
        assert events, case["case_id"]
        assert {e["case_id"] for e in events} == {case["case_id"]}
        seen.update(e["event_id"] for e in events)
        not_steps = [e for e in events if e["lifecycle"] not in (None, "complete")]
        assert len(not_steps) == case["other_events"]
        other.update(e["lifecycle"] for e in not_steps)
        steps += len(events) - len(not_steps)
    assert len(seen) == grouping["events"]
    assert steps == grouping["steps"]
    assert dict(other) == {i["lifecycle"]: i["events"] for i in grouping["other_events"]}


def _differences_of_every_member(
    api: ContractClient,  # noqa: F811
    grouping_id: str,
    clustering: str,
) -> int:
    """The number of changes of each difference is the member's distance."""
    checked = 0
    for max_edits in (1, 2, 3):
        groups = pages(api, CLUSTERS, clustering_id=clustering, params={"max_edits": max_edits})
        for group in groups:
            head = group["representative"]["number"]
            members = pages(
                api,
                MEMBERS,
                clustering_id=clustering,
                params={"max_edits": max_edits, "representative": head},
            )
            for member in members[1:]:
                found = get(
                    api,
                    DIFFERENCE,
                    grouping_id=grouping_id,
                    number=member["variant"]["number"],
                    params={"from": head},
                )
                changed = [c for c in found["changes"] if c["op"] != "keep"]
                assert found["distance"] == len(changed) == member["distance"]
                checked += 1
    return checked


@pytest.mark.parametrize("log", LOGS)
def test_every_number_equals_its_list_and_every_case_has_its_events(
    log: str,
    ingestion_settings: Settings,
    api: ContractClient,  # noqa: F811
    variant_queue: InlineVariantQueue,  # noqa: F811
    import_dataset: Callable[..., uuid.UUID],  # noqa: F811
    tmp_path: Path,
) -> None:
    dataset = import_dataset(_source(log, tmp_path), log, LIFECYCLE_MAPPING)
    grouping_id = grouped(api, dataset)

    seen = reconcile(api, grouping_id, page=40)

    cases = seen["cases"]
    assert cases
    _events_of_every_case(api, dataset, seen["grouping"], cases)

    # Two adjoining periods, split at the middle start, and the same with a last step.
    starts = sorted(c["started_at"] for c in pages(api, CASES, grouping_id=grouping_id))
    split = starts[len(starts) // 2]
    last = seen["ranking"][0]["variant"]["number"]
    steps = pages(
        api,
        "/api/v1/variant-groupings/{grouping_id}/variants/{number}/steps",
        grouping_id=grouping_id,
        number=last,
    )
    ends = [steps[-1]["activity"]]
    before, after = {"period": {"to": split}}, {"period": {"from": split}}
    for a, b in (
        (before, after),
        ({**before, "ends_with": ends}, {**after, "ends_with": ends}),
        ({"starts_with": [steps[0]["activity"]]}, {"ends_with": ends}),
    ):
        reconcile_filtered(api, grouping_id, a)
        reconcile_comparison(api, compared(api, grouping_id, a, b))

    clustering = clustered(ingestion_settings, variant_queue, grouping_id)
    _, members = reconcile_clustering(api, clustering)
    checked = _differences_of_every_member(api, grouping_id, clustering)
    if members["members"]:
        joined = sum(
            1
            for by_position in members["members"].values()
            for position, (head, _) in by_position.items()
            if int(position) != head
        )
        assert checked == joined
