"""Job state transitions (ADR-0015). Synchronous; the caller owns the transaction.

Every transition is a single conditional UPDATE, so concurrent workers cannot both win:

    pending ──claim──▶ validating ──▶ processing ──▶ completed
       │                   │               │
       └───────────────────┴───────────────┴──────▶ failed

A worker holds a *lease* while it works and renews it as it makes progress. A job stuck
in ``validating`` or ``processing`` with an expired lease (its worker died) can be
claimed again; the new attempt starts from scratch.
"""

import uuid
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import timedelta
from typing import Any, cast

from sqlalchemy import Connection, Table, and_, delete, func, or_, select, update

from pulse.modules.ingestion.models import IngestionJob, IngestionRejection, JobStatus
from pulse.modules.ingestion.normalize import Rejection
from pulse.modules.ingestion.options import IngestionOptions

JOB = cast(Table, IngestionJob.__table__)


class LeaseLostError(Exception):
    """Another worker took the job over; this worker must stop without writing."""


@dataclass(frozen=True)
class Lease:
    """Ownership of one attempt: the worker *and* the attempt number it claimed.

    The attempt number is a fencing token. A stale worker, even one that reuses the same
    owner name (a redelivered task), cannot write once a newer attempt has claimed the job.
    """

    owner: str
    attempt: int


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
    now = func.now()
    row = connection.execute(
        update(JOB)
        .where(
            JOB.c.id == job_id,
            or_(
                JOB.c.status == JobStatus.PENDING,
                and_(
                    JOB.c.status.in_([JobStatus.VALIDATING, JobStatus.PROCESSING]),
                    JOB.c.lease_expires_at < now,
                ),
            ),
        )
        .values(
            status=JobStatus.VALIDATING,
            attempts=JOB.c.attempts + 1,
            lease_owner=owner,
            lease_expires_at=now + timedelta(seconds=lease_seconds),
            records_processed=0,
            started_at=func.coalesce(JOB.c.started_at, now),
            updated_at=now,
        )
        .returning(
            JOB.c.id,
            JOB.c.attempts,
            JOB.c.dataset_name,
            JOB.c.source_filename,
            JOB.c.source_format,
            JOB.c.source_sha256,
            JOB.c.source_bytes,
            JOB.c.options,
        )
    ).one_or_none()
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


def _owned(job_id: uuid.UUID, lease: Lease) -> Any:
    return and_(
        JOB.c.id == job_id,
        JOB.c.lease_owner == lease.owner,
        JOB.c.attempts == lease.attempt,
        JOB.c.status.in_([JobStatus.VALIDATING, JobStatus.PROCESSING]),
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
    values: dict[str, Any] = {
        "lease_expires_at": func.now() + timedelta(seconds=lease_seconds),
        "updated_at": func.now(),
    }
    if records_processed is not None:
        values["records_processed"] = records_processed
    if status is not None:
        values["status"] = status
    result = connection.execute(update(JOB).where(_owned(job_id, lease)).values(**values))
    if result.rowcount == 0:
        raise LeaseLostError(str(job_id))


def complete(
    connection: Connection,
    job_id: uuid.UUID,
    lease: Lease,
    *,
    dataset_id: uuid.UUID,
    report: dict[str, Any],
) -> None:
    result = connection.execute(
        update(JOB)
        .where(_owned(job_id, lease), JOB.c.status == JobStatus.PROCESSING)
        .values(
            status=JobStatus.COMPLETED,
            dataset_id=dataset_id,
            report=report,
            lease_owner=None,
            lease_expires_at=None,
            finished_at=func.now(),
            updated_at=func.now(),
        )
    )
    if result.rowcount == 0:
        raise LeaseLostError(str(job_id))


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
    condition = (
        _owned(job_id, lease)
        if lease is not None
        else and_(JOB.c.id == job_id, JOB.c.status.notin_([JobStatus.COMPLETED, JobStatus.FAILED]))
    )
    result = connection.execute(
        update(JOB)
        .where(condition)
        .values(
            status=JobStatus.FAILED,
            error_code=code,
            error_detail=detail[:1000],
            report=report,
            lease_owner=None,
            lease_expires_at=None,
            finished_at=func.now(),
            updated_at=func.now(),
        )
    )
    return result.rowcount > 0


def release(connection: Connection, job_id: uuid.UUID, lease: Lease) -> None:
    """Expire the lease now, so a retry can claim the job immediately."""
    connection.execute(update(JOB).where(_owned(job_id, lease)).values(lease_expires_at=func.now()))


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
    status = connection.scalar(select(JOB.c.status).where(JOB.c.id == job_id))
    return status in {JobStatus.VALIDATING, JobStatus.PROCESSING}
