"""Job leases of both computations, on the shared protocol of ``pulse.leasing`` (ADR-0050).

One job table with a ``kind`` serves the organisational analysis and the SLA evaluation. States:
``pending`` -> (claim) -> ``running`` -> ``completed``; ``pending`` or ``running`` -> ``failed``.
A running job whose lease expired can be claimed again.
"""

import uuid
from dataclasses import dataclass
from typing import Any, cast

from sqlalchemy import Table

from pulse.leasing import CeleryJobQueue, Lease, LeasedJobs
from pulse.modules.organization.models import (
    OrganizationJob,
    OrganizationKind,
    OrganizationStatus,
)

TASK_NAME = "pulse.organization.run"
RECONCILE_TASK_NAME = "pulse.organization.reconcile"

JOBS = LeasedJobs(
    table=cast(Table, OrganizationJob.__table__),
    pending=OrganizationStatus.PENDING,
    running=(OrganizationStatus.RUNNING,),
    completed=OrganizationStatus.COMPLETED,
    failed=OrganizationStatus.FAILED,
)


class OrganizationQueue(CeleryJobQueue):
    def __init__(self, app: Any) -> None:
        super().__init__(app, TASK_NAME)


@dataclass(frozen=True)
class ClaimedOrganizationJob:
    id: uuid.UUID
    attempts: int
    kind: OrganizationKind
    dataset_id: uuid.UUID
    rule_id: uuid.UUID | None
    rule_checksum: str | None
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
) -> ClaimedOrganizationJob | None:
    row = JOBS.claim(
        connection,
        job_id,
        owner,
        lease_seconds,
        returning=(
            "kind",
            "dataset_id",
            "rule_id",
            "rule_checksum",
            "cache_key",
            "dataset_fingerprint",
            "algorithm",
            "algorithm_version",
            "config",
        ),
    )
    if row is None:
        return None
    return ClaimedOrganizationJob(
        id=row.id,
        attempts=row.attempts,
        kind=OrganizationKind(row.kind),
        dataset_id=row.dataset_id,
        rule_id=row.rule_id,
        rule_checksum=row.rule_checksum,
        cache_key=row.cache_key,
        dataset_fingerprint=row.dataset_fingerprint,
        algorithm=row.algorithm,
        algorithm_version=row.algorithm_version,
        config=row.config,
        owner=owner,
    )
