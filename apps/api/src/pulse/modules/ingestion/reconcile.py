"""Periodic recovery for ingestion jobs (ADR-0015).

PostgreSQL is the state of record, so recovery reads it rather than trusting the broker.
Each run is bounded and idempotent, and safe to run on several machines at once: handing
a job over twice is harmless, because only one worker can claim it.

A run:

1. re-enqueues **pending** jobs that were never handed to the broker (the API stopped
   between commit and enqueue, or the broker was down), or whose message has been
   waiting longer than the grace period (lost in the broker);
2. re-enqueues **in-progress** jobs whose lease expired after their last hand-over
   (crashed worker, or a ``busy`` retry chain that ran out). The new claim either
   resumes the job or ends it as ``attempts_exhausted``;
3. deletes **orphaned files**: staged uploads whose job is finished or unknown, and
   abandoned previews, once they are older than the file grace period.
"""

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path

import structlog
from sqlalchemy import DateTime, Engine, and_, func, literal, or_, select, update

from pulse.config import Settings
from pulse.modules.ingestion.models import TERMINAL_STATUSES, IngestionJob, JobStatus
from pulse.modules.ingestion.queue import JobQueue

logger = structlog.get_logger("pulse.ingestion.reconcile")

BATCH = 100


@dataclass(frozen=True)
class ReconcileReport:
    requeued_pending: int
    requeued_expired: int
    removed_files: int


def _requeue(engine: Engine, queue: JobQueue, condition: object) -> int:
    with engine.begin() as connection:
        job_ids = connection.scalars(
            select(IngestionJob.id)
            .where(condition)  # type: ignore[arg-type]
            .order_by(IngestionJob.created_at)
            .limit(BATCH)
            .with_for_update(skip_locked=True)
        ).all()
        for job_id in job_ids:
            queue.enqueue(job_id)
            connection.execute(
                update(IngestionJob).where(IngestionJob.id == job_id).values(enqueued_at=func.now())
            )
    return len(job_ids)


def _remove_orphans(engine: Engine, upload_dir: Path, older_than: datetime) -> int:
    if not upload_dir.is_dir():
        return 0
    removed = 0
    candidates = [
        path
        for path in upload_dir.glob("*.upload")
        if datetime.fromtimestamp(path.stat().st_mtime, UTC) < older_than
    ]
    with engine.connect() as connection:
        for path in candidates:
            stem = path.name.removesuffix(".upload")
            if not stem.startswith("preview-"):
                try:
                    job_id = uuid.UUID(stem)
                except ValueError:
                    continue  # not ours: leave it alone
                status = connection.scalar(
                    select(IngestionJob.status).where(IngestionJob.id == job_id)
                )
                if status is not None and status not in TERMINAL_STATUSES:
                    continue  # still needed by a live job
            path.unlink(missing_ok=True)
            removed += 1
    return removed


def reconcile(
    engine: Engine, settings: Settings, queue: JobQueue, *, now: datetime | None = None
) -> ReconcileReport:
    # Job timestamps come from PostgreSQL's clock, so they are compared with it too: a
    # worker whose clock drifts cannot shift the grace periods. File ages use this
    # machine's clock, like the file system that records them.
    db_now = func.now() if now is None else literal(now, DateTime(timezone=True))
    handed_over = func.coalesce(IngestionJob.enqueued_at, IngestionJob.created_at)
    pending = _requeue(
        engine,
        queue,
        and_(
            IngestionJob.status == JobStatus.PENDING,
            handed_over < db_now - timedelta(seconds=settings.reconcile_pending_seconds),
        ),
    )
    expired = _requeue(
        engine,
        queue,
        and_(
            IngestionJob.status.in_([JobStatus.VALIDATING, JobStatus.PROCESSING]),
            IngestionJob.lease_expires_at < db_now,
            or_(IngestionJob.enqueued_at.is_(None), handed_over < IngestionJob.lease_expires_at),
        ),
    )
    file_cutoff = (now or datetime.now(UTC)) - timedelta(seconds=settings.orphan_upload_seconds)
    removed = _remove_orphans(engine, settings.upload_dir, file_cutoff)
    report = ReconcileReport(pending, expired, removed)
    if pending or expired or removed:
        logger.info(
            "ingestion.reconciled",
            requeued_pending=pending,
            requeued_expired=expired,
            removed_files=removed,
        )
    return report
