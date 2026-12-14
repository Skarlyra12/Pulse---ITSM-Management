"""Celery tasks for discovery. Retries cover transient infrastructure errors only."""

import uuid
from functools import cache

from celery import Task, current_app, shared_task
from sqlalchemy import Engine

from pulse.config import get_settings
from pulse.database import create_sync_engine
from pulse.leasing import TRANSIENT_ERRORS
from pulse.modules.discovery.jobs import JOBS, RECONCILE_TASK_NAME, TASK_NAME, DiscoveryQueue
from pulse.modules.discovery.pipeline import DiscoveryPipeline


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
def run_discovery(self: Task, job_id: str) -> str:  # type: ignore[type-arg]
    # `busy` is acknowledged like any outcome; if the holder dies, its lease expires and
    # the reconciler hands the job over (as for ingestion, ADR-0015).
    owner = f"{self.request.hostname}:{self.request.id}"
    return DiscoveryPipeline(_engine(), get_settings(), owner=owner).run(uuid.UUID(job_id)).value


@shared_task(name=RECONCILE_TASK_NAME, ignore_result=True)
def reconcile_discovery() -> dict[str, int]:
    """Periodic hand-over of discovery jobs whose message was lost or whose worker died."""
    settings = get_settings()
    pending, expired = JOBS.requeue_stale(
        _engine(), DiscoveryQueue(current_app), grace_seconds=settings.reconcile_pending_seconds
    )
    return {"requeued_pending": pending, "requeued_expired": expired}
