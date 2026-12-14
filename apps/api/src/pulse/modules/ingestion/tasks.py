"""Celery task for ingestion jobs. Retries cover transient infrastructure errors only."""

import uuid
from functools import cache

from celery import Task, current_app, shared_task
from sqlalchemy import Engine

from pulse.config import get_settings
from pulse.database import create_sync_engine
from pulse.modules.ingestion.pipeline import TRANSIENT_ERRORS, IngestionPipeline, Outcome
from pulse.modules.ingestion.queue import TASK_NAME, CeleryJobQueue
from pulse.modules.ingestion.reconcile import reconcile

RECONCILE_TASK_NAME = "pulse.ingestion.reconcile"


@cache
def _engine() -> Engine:
    return create_sync_engine(get_settings())


@shared_task(
    name=TASK_NAME,
    bind=True,
    autoretry_for=TRANSIENT_ERRORS,
    retry_backoff=2,
    retry_backoff_max=60,
    retry_jitter=True,
    max_retries=5,
)
def run_ingestion(self: Task, job_id: str) -> str:  # type: ignore[type-arg]
    owner = f"{self.request.hostname}:{self.request.id}"
    settings = get_settings()
    outcome = IngestionPipeline(_engine(), settings, owner=owner).run(uuid.UUID(job_id))
    if outcome is Outcome.BUSY:
        # Delivered while another worker holds the lease (for example a premature
        # redelivery after a pool process died). Come back once the lease can expire,
        # instead of acknowledging and leaving the job stranded.
        raise self.retry(countdown=settings.ingestion_lease_seconds + 5)
    return outcome.value


@shared_task(name=RECONCILE_TASK_NAME, ignore_result=True)
def reconcile_ingestion() -> dict[str, int]:
    """Periodic recovery of stuck jobs and orphaned files (scheduled by Celery beat)."""
    report = reconcile(_engine(), get_settings(), CeleryJobQueue(current_app))
    return {
        "requeued_pending": report.requeued_pending,
        "requeued_expired": report.requeued_expired,
        "removed_files": report.removed_files,
    }
