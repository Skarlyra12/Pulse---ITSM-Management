"""Celery tasks for conformance checking. Retries cover transient infrastructure errors only."""

import uuid
from functools import cache

from celery import Task, current_app, shared_task
from sqlalchemy import Engine

from pulse.config import get_settings
from pulse.database import create_sync_engine
from pulse.leasing import LEASED_TASK
from pulse.modules.conformance.jobs import (
    JOBS,
    RECONCILE_TASK_NAME,
    TASK_NAME,
    ConformanceQueue,
)
from pulse.modules.conformance.pipeline import ConformancePipeline


@cache
def _engine() -> Engine:
    return create_sync_engine(get_settings())


@shared_task(name=TASK_NAME, **LEASED_TASK)
def run_conformance(self: Task, job_id: str) -> str:  # type: ignore[type-arg]
    # `busy` is acknowledged like any outcome; if the holder dies, its lease expires and
    # the reconciler hands the job over (as for discovery, ADR-0021).
    owner = f"{self.request.hostname}:{self.request.id}"
    return ConformancePipeline(_engine(), get_settings(), owner=owner).run(uuid.UUID(job_id)).value


@shared_task(name=RECONCILE_TASK_NAME, ignore_result=True)
def reconcile_conformance() -> dict[str, int]:
    """Periodic hand-over of conformance jobs whose message was lost or whose worker died."""
    settings = get_settings()
    pending, expired = JOBS.requeue_stale(
        _engine(), ConformanceQueue(current_app), grace_seconds=settings.reconcile_pending_seconds
    )
    return {"requeued_pending": pending, "requeued_expired": expired}
