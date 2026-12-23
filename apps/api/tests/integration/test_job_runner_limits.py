"""Two limits of the shared job runner that no other test pins (TB-13, review).

The parity file shows that a job fails once its attempts are used up. It does not show that
the last allowed attempt still runs, and it names the retry options of the run tasks one by
one, so an added option would pass. Both are pinned here, for all four pipelines.
"""

import pytest
from sqlalchemy import Engine, update
from test_discovery import import_dataset  # noqa: F401  # a fixture the subjects need
from test_job_runner_parity import Subject, _row, subject  # noqa: F401  # the four pipelines

from pulse.config import Settings
from pulse.leasing import LEASED_TASK, TRANSIENT_ERRORS, Outcome

pytestmark = pytest.mark.integration


def test_the_last_allowed_attempt_still_runs(
    subject: Subject,  # noqa: F811
    sync_engine: Engine,
    ingestion_settings: Settings,
) -> None:
    job_id = subject.pending()
    table = subject.row
    with sync_engine.begin() as connection:
        connection.execute(
            update(table).where(table.id == job_id).values(attempts=subject.max_attempts - 1)
        )

    assert subject.pipeline(sync_engine, ingestion_settings).run(job_id) is Outcome.COMPLETED

    assert _row(sync_engine, subject, job_id).attempts == subject.max_attempts


def test_the_run_tasks_have_exactly_these_options() -> None:
    assert dict(LEASED_TASK) == {
        "bind": True,
        "autoretry_for": TRANSIENT_ERRORS,
        "retry_backoff": 2,
        "retry_backoff_max": 60,
        "retry_jitter": True,
        "max_retries": 5,
    }
