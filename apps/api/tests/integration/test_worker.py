from collections.abc import Callable

import pytest
from celery.contrib.testing.worker import start_worker

from pulse.celery_app import create_celery_app
from pulse.config import Settings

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
