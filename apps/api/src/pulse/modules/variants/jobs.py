"""Variant job leases, on the shared protocol of ``pulse.leasing`` (ADR-0040).

One job table with a ``kind`` serves all three computations. States: ``pending`` -> (claim) ->
``running`` -> ``completed``; ``pending`` or ``running`` -> ``failed``. A running job whose
lease expired can be claimed again.
"""

import uuid
from dataclasses import dataclass
from typing import Any, cast

from sqlalchemy import Table

from pulse.leasing import CeleryJobQueue, Lease, LeasedJobs
from pulse.modules.variants.models import VariantJob, VariantKind, VariantStatus

TASK_NAME = "pulse.variants.run"
RECONCILE_TASK_NAME = "pulse.variants.reconcile"

JOBS = LeasedJobs(
    table=cast(Table, VariantJob.__table__),
    pending=VariantStatus.PENDING,
    running=(VariantStatus.RUNNING,),
    completed=VariantStatus.COMPLETED,
    failed=VariantStatus.FAILED,
)


class VariantQueue(CeleryJobQueue):
    def __init__(self, app: Any) -> None:
        super().__init__(app, TASK_NAME)


@dataclass(frozen=True)
class ClaimedVariantJob:
    id: uuid.UUID
    attempts: int
    kind: VariantKind
    dataset_id: uuid.UUID
    grouping_id: uuid.UUID | None
    cache_key: str
    dataset_fingerprint: str
    algorithm: str
    algorithm_version: str
    config: dict[str, Any]
    owner: str

    @property
    def lease(self) -> Lease:
        return Lease(self.owner, self.attempts)


def claim(
    connection: Any, job_id: uuid.UUID, owner: str, lease_seconds: int
) -> ClaimedVariantJob | None:
    row = JOBS.claim(
        connection,
        job_id,
        owner,
        lease_seconds,
        returning=(
            "kind",
            "dataset_id",
            "grouping_id",
            "cache_key",
            "dataset_fingerprint",
            "algorithm",
            "algorithm_version",
            "config",
        ),
    )
    if row is None:
        return None
    return ClaimedVariantJob(
        id=row.id,
        attempts=row.attempts,
        kind=VariantKind(row.kind),
        dataset_id=row.dataset_id,
        grouping_id=row.grouping_id,
        cache_key=row.cache_key,
        dataset_fingerprint=row.dataset_fingerprint,
        algorithm=row.algorithm,
        algorithm_version=row.algorithm_version,
        config=row.config,
        owner=owner,
    )
