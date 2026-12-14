"""Job state transitions (ADR-0015). Synchronous; the caller owns the transaction.

Every transition is a single conditional UPDATE, so concurrent workers cannot both win:

    pending ──claim──▶ validating ──▶ processing ──▶ completed
       │                   │               │
       └───────────────────┴───────────────┴──────▶ failed

A worker holds a *lease* while it works and renews it as it makes progress. A job stuck
in ``validating`` or ``processing`` with an expired lease (its worker died) can be
claimed again; the new attempt starts from scratch. The lease mechanics are shared with
other job types in ``pulse.leasing``.
"""

import uuid
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any, cast

from sqlalchemy import Connection, Table, delete

from pulse.leasing import Lease, LeasedJobs, LeaseLostError
from pulse.modules.ingestion.models import IngestionJob, IngestionRejection, JobStatus
from pulse.modules.ingestion.normalize import Rejection
from pulse.modules.ingestion.options import IngestionOptions

__all__ = [
    "JOBS",
    "ClaimedJob",
    "Lease",
    "LeaseLostError",
    "claim",
    "complete",
    "fail",
    "is_in_progress",
    "release",
    "renew",
    "replace_rejections",
]

JOBS = LeasedJobs(
    table=cast(Table, IngestionJob.__table__),
    pending=JobStatus.PENDING,
    running=(JobStatus.VALIDATING, JobStatus.PROCESSING),
    completed=JobStatus.COMPLETED,
    failed=JobStatus.FAILED,
)


@dataclass(frozen=True)
class ClaimedJob:
    id: uuid.UUID
    attempts: int
    dataset_name: str
    source_filename: str
    source_format: str
    source_sha256: str
    source_bytes: int
    options: IngestionOptions
    owner: str

    @property
    def lease(self) -> Lease:
        return Lease(self.owner, self.attempts)


def claim(
    connection: Connection, job_id: uuid.UUID, owner: str, lease_seconds: int
) -> ClaimedJob | None:
    """Take the job if it is pending, or in progress with an expired lease."""
    row = JOBS.claim(
        connection,
        job_id,
        owner,
        lease_seconds,
        returning=(
            "dataset_name",
            "source_filename",
            "source_format",
            "source_sha256",
            "source_bytes",
            "options",
        ),
        reset={"records_processed": 0},
    )
    if row is None:
        return None
    return ClaimedJob(
        id=row.id,
        attempts=row.attempts,
        dataset_name=row.dataset_name,
        source_filename=row.source_filename,
        source_format=row.source_format,
        source_sha256=row.source_sha256,
        source_bytes=row.source_bytes,
        options=IngestionOptions.model_validate(row.options),
        owner=owner,
    )


def renew(
    connection: Connection,
    job_id: uuid.UUID,
    lease: Lease,
    lease_seconds: int,
    *,
    records_processed: int | None = None,
    status: JobStatus | None = None,
) -> None:
    values: dict[str, Any] = {}
    if records_processed is not None:
        values["records_processed"] = records_processed
    if status is not None:
        values["status"] = status
    JOBS.renew(connection, job_id, lease, lease_seconds, **values)


def complete(
    connection: Connection,
    job_id: uuid.UUID,
    lease: Lease,
    *,
    dataset_id: uuid.UUID,
    report: dict[str, Any],
) -> None:
    JOBS.complete(
        connection,
        job_id,
        lease,
        from_status=JobStatus.PROCESSING,
        dataset_id=dataset_id,
        report=report,
    )


def fail(
    connection: Connection,
    job_id: uuid.UUID,
    lease: Lease | None,
    *,
    code: str,
    detail: str,
    report: dict[str, Any] | None,
) -> bool:
    """Mark the job failed. With a lease, only if that attempt still owns the job."""
    return JOBS.fail(connection, job_id, lease, code=code, detail=detail, report=report)


def release(connection: Connection, job_id: uuid.UUID, lease: Lease) -> None:
    """Expire the lease now, so a retry can claim the job immediately."""
    JOBS.release(connection, job_id, lease)


def replace_rejections(
    connection: Connection, job_id: uuid.UUID, rejections: Iterable[Rejection]
) -> None:
    connection.execute(delete(IngestionRejection).where(IngestionRejection.job_id == job_id))
    raw = connection.connection.driver_connection
    statement = "COPY ingestion_rejection (job_id, source_sequence, reason, field) FROM STDIN"
    with raw.cursor() as cursor, cursor.copy(statement) as copy:  # type: ignore[union-attr]
        for rejection in rejections:
            copy.write_row(
                (job_id, rejection.source_sequence, rejection.reason.value, rejection.field)
            )


def is_in_progress(connection: Connection, job_id: uuid.UUID) -> bool:
    """True if another worker currently holds the job (validating/processing)."""
    return JOBS.is_running(connection, job_id)
