"""Conformance job leases, on the shared protocol of ``pulse.leasing`` (ADR-0046).

States: ``pending`` -> (claim) -> ``running`` -> ``completed``; ``pending`` or ``running`` ->
``failed``. A running job whose lease expired can be claimed again.
"""

import uuid
from dataclasses import dataclass
from typing import Any, cast

from sqlalchemy import Table

from pulse.leasing import CeleryJobQueue, Lease, LeasedJobs
from pulse.modules.conformance.models import ConformanceJob, ConformanceStatus

TASK_NAME = "pulse.conformance.run"
RECONCILE_TASK_NAME = "pulse.conformance.reconcile"

JOBS = LeasedJobs(
    table=cast(Table, ConformanceJob.__table__),
    pending=ConformanceStatus.PENDING,
    running=(ConformanceStatus.RUNNING,),
    completed=ConformanceStatus.COMPLETED,
    failed=ConformanceStatus.FAILED,
)


class ConformanceQueue(CeleryJobQueue):
    def __init__(self, app: Any) -> None:
        super().__init__(app, TASK_NAME)


@dataclass(frozen=True)
class ClaimedConformanceJob:
    id: uuid.UUID
    attempts: int
    dataset_id: uuid.UUID
    model_id: uuid.UUID
    model_checksum: str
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
) -> ClaimedConformanceJob | None:
    row = JOBS.claim(
        connection,
        job_id,
        owner,
        lease_seconds,
        returning=(
            "dataset_id",
            "model_id",
            "model_checksum",
            "cache_key",
            "dataset_fingerprint",
            "algorithm",
            "algorithm_version",
            "config",
        ),
    )
    if row is None:
        return None
    return ClaimedConformanceJob(
        id=row.id,
        attempts=row.attempts,
        dataset_id=row.dataset_id,
        model_id=row.model_id,
        model_checksum=row.model_checksum,
        cache_key=row.cache_key,
        dataset_fingerprint=row.dataset_fingerprint,
        algorithm=row.algorithm,
        algorithm_version=row.algorithm_version,
        config=row.config,
        owner=owner,
    )
