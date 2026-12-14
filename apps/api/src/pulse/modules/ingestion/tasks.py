"""Celery task for ingestion jobs. Retries cover transient infrastructure errors only."""

import uuid
from functools import cache

from celery import Task, shared_task
from sqlalchemy import Engine

from pulse.config import get_settings
from pulse.database import create_sync_engine
from pulse.modules.ingestion.pipeline import TRANSIENT_ERRORS, IngestionPipeline, Outcome
from pulse.modules.ingestion.queue import TASK_NAME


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
