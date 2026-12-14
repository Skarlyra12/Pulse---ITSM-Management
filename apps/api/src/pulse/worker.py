"""Celery application for background work (event log import, discovery jobs, ...).

Phase 00 defines no tasks. The worker only proves that the asynchronous tier starts,
connects to the broker, logs through the shared pipeline, and answers health pings.

Run it with ``celery -A pulse.worker worker``.
"""

from typing import Any

from celery import Celery
from celery.signals import setup_logging

from pulse.config import Settings, get_settings
from pulse.observability import configure_logging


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
        timezone="UTC",
        enable_utc=True,
    )
    return app


@setup_logging.connect
def _use_pulse_logging(**_: Any) -> None:
    settings = get_settings()
    configure_logging(level=settings.log_level, log_format=settings.log_format)


celery_app = create_celery_app(get_settings())
