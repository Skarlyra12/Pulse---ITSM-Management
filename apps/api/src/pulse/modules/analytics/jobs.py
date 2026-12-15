"""Analytics job leases, on the shared protocol of ``pulse.leasing`` (ADR-0030).

States: ``pending`` -> (claim) -> ``running`` -> ``completed``; ``pending`` or ``running``
-> ``failed``. A running job whose lease expired can be claimed again.
"""

import uuid
from dataclasses import dataclass
from typing import Any, cast

from sqlalchemy import Table

from pulse.leasing import CeleryJobQueue, Lease, LeasedJobs
from pulse.modules.analytics.engine import AnalyticsConfig
from pulse.modules.analytics.models import AnalyticsJob, AnalyticsStatus

TASK_NAME = "pulse.analytics.run"
RECONCILE_TASK_NAME = "pulse.analytics.reconcile"

JOBS = LeasedJobs(
    table=cast(Table, AnalyticsJob.__table__),
    pending=AnalyticsStatus.PENDING,
    running=(AnalyticsStatus.RUNNING,),
    completed=AnalyticsStatus.COMPLETED,
    failed=AnalyticsStatus.FAILED,
)


class AnalyticsQueue(CeleryJobQueue):
    def __init__(self, app: Any) -> None:
        super().__init__(app, TASK_NAME)


@dataclass(frozen=True)
class ClaimedAnalytics:
    id: uuid.UUID
    attempts: int
    dataset_id: uuid.UUID
    model_id: uuid.UUID
    cache_key: str
    dataset_fingerprint: str
    model_checksum: str
    algorithm_version: str
    config: AnalyticsConfig
    owner: str

    @property
    def lease(self) -> Lease:
        return Lease(self.owner, self.attempts)


def claim(
    connection: Any, job_id: uuid.UUID, owner: str, lease_seconds: int
) -> ClaimedAnalytics | None:
    row = JOBS.claim(
        connection,
        job_id,
        owner,
        lease_seconds,
        returning=(
            "dataset_id",
            "model_id",
            "cache_key",
            "dataset_fingerprint",
            "model_checksum",
            "algorithm_version",
            "config",
        ),
    )
    if row is None:
        return None
    return ClaimedAnalytics(
        id=row.id,
        attempts=row.attempts,
        dataset_id=row.dataset_id,
        model_id=row.model_id,
        cache_key=row.cache_key,
        dataset_fingerprint=row.dataset_fingerprint,
        model_checksum=row.model_checksum,
        algorithm_version=row.algorithm_version,
        config=AnalyticsConfig.from_normalized(row.config),
        owner=owner,
    )
