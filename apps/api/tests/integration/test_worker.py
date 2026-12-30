from collections.abc import Callable

import pytest
from celery.contrib.testing.worker import start_worker

from pulse.celery_app import create_celery_app
from pulse.config import Settings
from pulse.modules.analytics.jobs import RECONCILE_TASK_NAME as ANALYTICS_RECONCILE_TASK_NAME
from pulse.modules.analytics.jobs import TASK_NAME as ANALYTICS_TASK_NAME
from pulse.modules.conformance.jobs import RECONCILE_TASK_NAME as CONFORMANCE_RECONCILE_TASK_NAME
from pulse.modules.conformance.jobs import TASK_NAME as CONFORMANCE_TASK_NAME
from pulse.modules.discovery.jobs import RECONCILE_TASK_NAME as DISCOVERY_RECONCILE_TASK_NAME
from pulse.modules.discovery.jobs import TASK_NAME as DISCOVERY_TASK_NAME
from pulse.modules.ingestion.queue import TASK_NAME
from pulse.modules.ingestion.tasks import RECONCILE_TASK_NAME
from pulse.modules.organization.jobs import RECONCILE_TASK_NAME as ORGANIZATION_RECONCILE_TASK_NAME
from pulse.modules.organization.jobs import TASK_NAME as ORGANIZATION_TASK_NAME
from pulse.modules.variants.jobs import RECONCILE_TASK_NAME as VARIANTS_RECONCILE_TASK_NAME
from pulse.modules.variants.jobs import TASK_NAME as VARIANTS_TASK_NAME

pytestmark = pytest.mark.integration


def test_worker_connects_to_the_broker_and_answers_pings(
    make_settings: Callable[..., Settings], redis_url: str
) -> None:
    app = create_celery_app(make_settings(redis_url=redis_url))

    # The same broadcast ping that the Compose health check sends (`celery inspect ping`).
    with start_worker(app, pool="solo", perform_ping_check=False, shutdown_timeout=10):
        replies = app.control.ping(timeout=5)

    assert replies is not None
    assert len(replies) == 1
    ((_hostname, reply),) = replies[0].items()
    assert reply == {"ok": "pong"}


def test_the_worker_registers_every_task_and_schedules_reconciliation() -> None:
    # pulse.worker reads settings when imported, so load it only for this test.
    from pulse.worker import celery_app, settings  # noqa: PLC0415

    celery_app.loader.import_default_modules()

    assert {
        TASK_NAME, RECONCILE_TASK_NAME, DISCOVERY_TASK_NAME, DISCOVERY_RECONCILE_TASK_NAME,
        ANALYTICS_TASK_NAME, ANALYTICS_RECONCILE_TASK_NAME,
        VARIANTS_TASK_NAME, VARIANTS_RECONCILE_TASK_NAME,
        CONFORMANCE_TASK_NAME, CONFORMANCE_RECONCILE_TASK_NAME,
        ORGANIZATION_TASK_NAME, ORGANIZATION_RECONCILE_TASK_NAME,
    } <= set(celery_app.tasks)  # fmt: skip
    interval = settings.reconcile_interval_seconds
    schedule = {
        entry["task"]: (entry["schedule"], entry["options"])
        for entry in celery_app.conf.beat_schedule.values()
    }
    assert schedule == {
        RECONCILE_TASK_NAME: (interval, {"expires": interval}),
        DISCOVERY_RECONCILE_TASK_NAME: (interval, {"expires": interval}),
        ANALYTICS_RECONCILE_TASK_NAME: (interval, {"expires": interval}),
        VARIANTS_RECONCILE_TASK_NAME: (interval, {"expires": interval}),
        CONFORMANCE_RECONCILE_TASK_NAME: (interval, {"expires": interval}),
        ORGANIZATION_RECONCILE_TASK_NAME: (interval, {"expires": interval}),
    }
