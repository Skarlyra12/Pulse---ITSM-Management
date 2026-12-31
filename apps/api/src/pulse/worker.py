"""Celery worker entrypoint: ``celery -A pulse.worker worker``.

This is a composition root, like ``pulse.main``: it builds the Celery app from settings
and registers the task modules of the domain modules.
"""

from typing import Any

from celery.signals import setup_logging

from pulse.celery_app import create_celery_app
from pulse.config import get_settings
from pulse.modules.analytics.jobs import RECONCILE_TASK_NAME as ANALYTICS_RECONCILE_TASK
from pulse.modules.conformance.jobs import RECONCILE_TASK_NAME as CONFORMANCE_RECONCILE_TASK
from pulse.modules.discovery.jobs import RECONCILE_TASK_NAME as DISCOVERY_RECONCILE_TASK
from pulse.modules.ingestion.tasks import RECONCILE_TASK_NAME as INGESTION_RECONCILE_TASK
from pulse.modules.organization.jobs import RECONCILE_TASK_NAME as ORGANIZATION_RECONCILE_TASK
from pulse.modules.variants.jobs import RECONCILE_TASK_NAME as VARIANTS_RECONCILE_TASK
from pulse.observability import configure_logging

TASK_MODULES = (
    "pulse.modules.ingestion.tasks",
    "pulse.modules.discovery.tasks",
    "pulse.modules.analytics.tasks",
    "pulse.modules.variants.tasks",
    "pulse.modules.conformance.tasks",
    "pulse.modules.organization.tasks",
)


@setup_logging.connect
def _use_pulse_logging(**_: Any) -> None:
    settings = get_settings()
    configure_logging(level=settings.log_level, log_format=settings.log_format)


settings = get_settings()
celery_app = create_celery_app(settings)
celery_app.conf.imports = TASK_MODULES
# Run by exactly one `celery beat` process (the `scheduler` Compose service). The task is
# idempotent, so an accidental second scheduler only repeats harmless work.
celery_app.conf.beat_schedule = {
    "reconcile-ingestion": {
        "task": INGESTION_RECONCILE_TASK,
        "schedule": settings.reconcile_interval_seconds,
        # A run that waited longer than one interval behind long imports is superseded
        # by the next one: drop it instead of running a backlog of identical runs.
        "options": {"expires": settings.reconcile_interval_seconds},
    },
    "reconcile-discovery": {
        "task": DISCOVERY_RECONCILE_TASK,
        "schedule": settings.reconcile_interval_seconds,
        "options": {"expires": settings.reconcile_interval_seconds},
    },
    "reconcile-analytics": {
        "task": ANALYTICS_RECONCILE_TASK,
        "schedule": settings.reconcile_interval_seconds,
        "options": {"expires": settings.reconcile_interval_seconds},
    },
    "reconcile-variants": {
        "task": VARIANTS_RECONCILE_TASK,
        "schedule": settings.reconcile_interval_seconds,
        "options": {"expires": settings.reconcile_interval_seconds},
    },
    "reconcile-conformance": {
        "task": CONFORMANCE_RECONCILE_TASK,
        "schedule": settings.reconcile_interval_seconds,
        "options": {"expires": settings.reconcile_interval_seconds},
    },
    "reconcile-organization": {
        "task": ORGANIZATION_RECONCILE_TASK,
        "schedule": settings.reconcile_interval_seconds,
        "options": {"expires": settings.reconcile_interval_seconds},
    },
}
