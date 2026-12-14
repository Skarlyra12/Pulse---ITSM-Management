"""Celery worker entrypoint: ``celery -A pulse.worker worker``.

This is a composition root, like ``pulse.main``: it builds the Celery app from settings
and registers the task modules of the domain modules.
"""

from typing import Any

from celery.signals import setup_logging

from pulse.celery_app import create_celery_app
from pulse.config import get_settings
from pulse.observability import configure_logging

TASK_MODULES = ("pulse.modules.ingestion.tasks",)


@setup_logging.connect
def _use_pulse_logging(**_: Any) -> None:
    settings = get_settings()
    configure_logging(level=settings.log_level, log_format=settings.log_format)


celery_app = create_celery_app(get_settings())
celery_app.conf.imports = TASK_MODULES
