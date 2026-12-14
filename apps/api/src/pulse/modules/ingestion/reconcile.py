"""Periodic recovery for ingestion jobs (ADR-0015).

PostgreSQL is the state of record, so recovery reads it rather than trusting the broker.
Each run is bounded and idempotent, and safe to run on several machines at once: handing
a job over twice is harmless, because only one worker can claim it.

A run:

1. re-enqueues **pending** jobs whose last hand-over is older than the grace period:
   the API stopped between commit and enqueue, the broker was down, or the message was
   lost. A job merely waiting behind a long queue gets a duplicate message, which costs
   one claim attempt (``busy`` or ``skipped``);
2. re-enqueues **in-progress** jobs whose lease expired (crashed worker): at once if
   nothing handed the job over since the lease expired, and again after each grace
   period if that message was lost too. The new claim either resumes the job or ends
   it as ``attempts_exhausted``;
3. deletes **orphaned files**: staged uploads whose job is finished or unknown, and
   abandoned previews, once they are older than the file grace period.

Hand-overs are recorded and committed before the messages are sent, so a broker error
never leaves a sent message unrecorded. A message that then fails to send is retried
after the grace period, and the rest of the run goes on.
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
        if job_ids:
            connection.execute(
                update(IngestionJob)
                .where(IngestionJob.id.in_(job_ids))
                .values(enqueued_at=func.now())
            )
    sent = 0
    for job_id in job_ids:
        try:
            queue.enqueue(job_id)
        except Exception:  # broker trouble: retried after the grace period
            logger.warning("ingestion.reconcile_enqueue_failed", job_id=str(job_id), exc_info=True)
        else:
            sent += 1
    return sent


def _older_than(path: Path, cutoff: datetime) -> bool:
    """False for a file that disappeared meanwhile (a job finishing removes its own)."""
    try:
        return datetime.fromtimestamp(path.stat().st_mtime, UTC) < cutoff
    except FileNotFoundError:
        return False


def _remove_orphans(engine: Engine, upload_dir: Path, older_than: datetime) -> int:
    if not upload_dir.is_dir():
        return 0
    removed = 0
    candidates = [path for path in upload_dir.glob("*.upload") if _older_than(path, older_than)]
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
    # The API's own enqueue happens when the job is created, so created_at stands in for
    # a hand-over the reconciler has not recorded.
    handed_over = func.coalesce(IngestionJob.enqueued_at, IngestionJob.created_at)
    grace_ended = db_now - timedelta(seconds=settings.reconcile_pending_seconds)
    pending = _requeue(
        engine,
        queue,
        and_(IngestionJob.status == JobStatus.PENDING, handed_over < grace_ended),
    )
    expired = _requeue(
        engine,
        queue,
        and_(
            IngestionJob.status.in_([JobStatus.VALIDATING, JobStatus.PROCESSING]),
            IngestionJob.lease_expires_at < db_now,
            or_(
                IngestionJob.enqueued_at.is_(None),  # never handed over since its claim
                IngestionJob.enqueued_at < IngestionJob.lease_expires_at,
                IngestionJob.enqueued_at < grace_ended,  # that hand-over was lost too
            ),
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
