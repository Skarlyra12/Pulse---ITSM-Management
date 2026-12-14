"""Celery application factory, free of side effects.

The API uses it to enqueue jobs; ``pulse.worker`` uses it to run them.
"""

from celery import Celery

from pulse.config import Settings


def create_celery_app(settings: Settings) -> Celery:
    app = Celery("pulse")
    app.conf.update(
        broker_url=str(settings.redis_url),
        broker_connection_retry_on_startup=True,
        task_serializer="json",
        result_serializer="json",
        accept_content=["json"],
        # Analytics jobs are long and CPU-bound: take one at a time, acknowledge only
        # after completion, so a crashed worker's job is redelivered, not lost.
        task_acks_late=True,
        task_reject_on_worker_lost=True,
        worker_prefetch_multiplier=1,
        worker_hijack_root_logger=False,
        task_ignore_result=True,
        timezone="UTC",
        enable_utc=True,
    )
    return app
