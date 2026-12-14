"""Recovery, fencing, versioning and the Celery task (review findings F-01 to F-04)."""

import json
import os
import threading
import time
import uuid
from collections.abc import Callable
from pathlib import Path
from typing import Any, cast

import pytest
from celery.exceptions import MaxRetriesExceededError
from fastapi.testclient import TestClient
from sqlalchemy import Engine, select, text
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from pulse.config import Settings
from pulse.main import create_app
from pulse.modules.event_logs.models import Dataset
from pulse.modules.event_logs.service import DatasetWriter, SourceFormat, StagingDataset
from pulse.modules.ingestion import jobs, tasks
from pulse.modules.ingestion.api import get_job_queue
from pulse.modules.ingestion.jobs import Lease, LeaseLostError
from pulse.modules.ingestion.models import IngestionJob, JobStatus
from pulse.modules.ingestion.pipeline import IngestionPipeline, Outcome, dataset_id_for
from pulse.modules.ingestion.reconcile import reconcile
from pulse.modules.ingestion.uploads import staged_path

pytestmark = pytest.mark.integration

TINY = Path(__file__).resolve().parents[4] / "datasets" / "synthetic" / "itsm-tiny" / "events.csv"
MAPPING = {"case_id": "case_id", "activity": "activity", "timestamp": "timestamp"}
Submit = Callable[..., uuid.UUID]


class RecordingQueue:
    def __init__(self) -> None:
        self.enqueued: list[uuid.UUID] = []

    def enqueue(self, job_id: uuid.UUID) -> None:
        self.enqueued.append(job_id)


def _job(engine: Engine, job_id: uuid.UUID) -> IngestionJob:
    with Session(engine) as session:
        job = session.get(IngestionJob, job_id)
        assert job is not None
        return job


def _expire_leases(engine: Engine) -> None:
    with engine.begin() as connection:
        connection.execute(
            text("UPDATE ingestion_job SET lease_expires_at = now() - interval '1 second'")
        )


def _options(name: str) -> dict[str, Any]:
    return {"dataset_name": name, "mapping": MAPPING}


# --- F-01: reconciliation -------------------------------------------------------------


def test_a_job_lost_between_commit_and_enqueue_is_recovered(
    ingestion_settings: Settings, sync_engine: Engine, make_settings: Callable[..., Settings]
) -> None:
    class BrokenQueue:
        def enqueue(self, job_id: uuid.UUID) -> None:
            raise ConnectionError("broker down")

    app = create_app(ingestion_settings)
    app.dependency_overrides[get_job_queue] = BrokenQueue
    with TestClient(app) as client:
        created = client.post(
            "/api/v1/ingestions",
            files={"file": ("e.csv", TINY.read_bytes())},
            data={"options": json.dumps(_options("lost"))},
        )
    assert created.status_code == 202  # accepted; the reconciler will hand it over
    job_id = uuid.UUID(created.json()["id"])
    assert _job(sync_engine, job_id).enqueued_at is None

    queue = RecordingQueue()
    settings = ingestion_settings.model_copy(update={"reconcile_pending_seconds": 0})
    report = reconcile(sync_engine, settings, queue)

    assert queue.enqueued == [job_id]
    assert report.requeued_pending == 1
    assert IngestionPipeline(sync_engine, settings).run(job_id) is Outcome.COMPLETED


def test_pending_jobs_inside_the_grace_period_are_left_alone(
    ingestion_settings: Settings, sync_engine: Engine, submit_job: Submit
) -> None:
    submit_job(TINY, _options("fresh"))
    queue = RecordingQueue()

    assert reconcile(sync_engine, ingestion_settings, queue).requeued_pending == 0
    assert queue.enqueued == []


def test_expired_leases_are_handed_over_once_and_resumed(
    ingestion_settings: Settings, sync_engine: Engine, submit_job: Submit
) -> None:
    job_id = submit_job(TINY, _options("expired"))
    with sync_engine.begin() as connection:
        assert jobs.claim(connection, job_id, "crashed-worker", 300) is not None
    _expire_leases(sync_engine)
    queue = RecordingQueue()

    first = reconcile(sync_engine, ingestion_settings, queue)
    second = reconcile(sync_engine, ingestion_settings, queue)

    assert (first.requeued_expired, second.requeued_expired) == (1, 0)
    assert IngestionPipeline(sync_engine, ingestion_settings).run(job_id) is Outcome.COMPLETED
    assert _job(sync_engine, job_id).attempts == 2


def test_an_exhausted_job_is_ended_by_the_next_claim(
    ingestion_settings: Settings, sync_engine: Engine, submit_job: Submit
) -> None:
    job_id = submit_job(TINY, _options("exhausted"))
    with sync_engine.begin() as connection:
        for _ in range(ingestion_settings.ingestion_max_attempts):
            assert jobs.claim(connection, job_id, "w", 300) is not None
            connection.execute(
                text("UPDATE ingestion_job SET lease_expires_at = now() - interval '1 second'")
            )
    reconcile(sync_engine, ingestion_settings, RecordingQueue())

    assert IngestionPipeline(sync_engine, ingestion_settings).run(job_id) is Outcome.FAILED
    assert _job(sync_engine, job_id).error_code == "attempts_exhausted"


def test_only_orphaned_and_abandoned_files_are_removed(
    ingestion_settings: Settings, sync_engine: Engine, submit_job: Submit
) -> None:
    live_job = submit_job(TINY, _options("live"))
    upload_dir = Path(ingestion_settings.upload_dir)
    old = time.time() - 2 * ingestion_settings.orphan_upload_seconds
    files = {
        "live": staged_path(upload_dir, live_job),
        "orphan": upload_dir / f"{uuid.uuid4()}.upload",
        "preview": upload_dir / "preview-abc.upload",
        "recent-orphan": upload_dir / f"{uuid.uuid4()}.upload",
        "not-ours": upload_dir / "notes.upload",
    }
    for name, path in files.items():
        if not path.exists():
            path.write_bytes(b"x")
        if name != "recent-orphan":
            os.utime(path, (old, old))

    report = reconcile(sync_engine, ingestion_settings, RecordingQueue())

    assert report.removed_files == 2
    assert {name for name, path in files.items() if path.exists()} == {
        "live",
        "recent-orphan",
        "not-ours",
    }


# --- F-02: fencing ----------------------------------------------------------------------


def test_a_stale_attempt_cannot_write_even_under_the_same_owner_name(
    ingestion_settings: Settings, sync_engine: Engine, submit_job: Submit
) -> None:
    job_id = submit_job(TINY, _options("fenced"))
    with sync_engine.begin() as connection:
        first = jobs.claim(connection, job_id, "worker-a", 300)
    assert first is not None
    _expire_leases(sync_engine)
    with sync_engine.begin() as connection:  # a redelivery under the same owner name
        second = jobs.claim(connection, job_id, "worker-a", 300)
    assert second is not None

    stale = Lease("worker-a", first.attempts)
    with sync_engine.begin() as connection:
        with pytest.raises(LeaseLostError):
            jobs.renew(connection, job_id, stale, 300)
        assert not jobs.fail(connection, job_id, stale, code="x", detail="x", report=None)
    with sync_engine.begin() as connection, pytest.raises(LeaseLostError):
        jobs.complete(connection, job_id, stale, dataset_id=uuid.uuid4(), report={})

    job = _job(sync_engine, job_id)
    assert (job.status, job.attempts, job.error_code) == (JobStatus.VALIDATING, 2, None)


class _TakenOverPipeline(IngestionPipeline):
    """Loses its lease right after validating: another attempt claims the job."""

    def _report(self, job: Any, validated: Any) -> Any:
        report = super()._report(job, validated)
        _expire_leases(self.engine)
        with self.engine.begin() as connection:
            assert jobs.claim(connection, job.id, self.owner, 300) is not None
        return report


def test_a_stale_worker_resuming_after_expiry_neither_publishes_nor_cleans_up(
    ingestion_settings: Settings, sync_engine: Engine, submit_job: Submit
) -> None:
    job_id = submit_job(TINY, _options("resumed"))

    outcome = _TakenOverPipeline(sync_engine, ingestion_settings, owner="same").run(job_id)

    assert outcome is Outcome.SKIPPED
    job = _job(sync_engine, job_id)
    assert (job.status, job.attempts, job.report) == (JobStatus.VALIDATING, 2, None)
    with Session(sync_engine) as session:
        assert session.scalars(select(Dataset)).all() == []
    assert staged_path(ingestion_settings.upload_dir, job_id).exists()


def test_a_stale_attempt_resuming_cannot_discard_the_current_staging_data(
    ingestion_settings: Settings, sync_engine: Engine, submit_job: Submit
) -> None:
    """A worker paused right after its claim wakes up after a newer attempt took over."""
    job_id = submit_job(TINY, _options("staging"))
    with sync_engine.begin() as connection:
        stale = jobs.claim(connection, job_id, "worker-a", 300)
    assert stale is not None
    _expire_leases(sync_engine)
    with sync_engine.begin() as connection:
        assert jobs.claim(connection, job_id, "worker-b", 300) is not None
        DatasetWriter().create_staging(  # the current attempt is loading
            connection,
            StagingDataset(
                id=dataset_id_for(job_id),
                name="staging",
                source_filename="events.csv",
                source_format=SourceFormat.CSV,
                source_sha256=stale.source_sha256,
                source_bytes=stale.source_bytes,
                ingestion_settings={},
                parser_version="test",
            ),
        )

    with pytest.raises(LeaseLostError):
        IngestionPipeline(sync_engine, ingestion_settings, owner="worker-a")._process(stale)

    with Session(sync_engine) as session:
        assert session.get(Dataset, dataset_id_for(job_id)) is not None


# --- F-03: monotonic versions ---------------------------------------------------------


def _versions(engine: Engine, name: str) -> list[int]:
    with Session(engine) as session:
        return sorted(
            v for v in session.scalars(select(Dataset.version).where(Dataset.name == name)) if v
        )


def test_a_deleted_versions_number_is_never_reused(
    ingestion_settings: Settings, sync_engine: Engine, submit_job: Submit
) -> None:
    pipeline = IngestionPipeline(sync_engine, ingestion_settings)
    for _ in range(2):
        pipeline.run(submit_job(TINY, _options("lineage")))
    with sync_engine.begin() as connection:
        connection.execute(text("DELETE FROM dataset WHERE name = 'lineage' AND version = 2"))

    pipeline.run(submit_job(TINY, _options("lineage")))

    assert _versions(sync_engine, "lineage") == [1, 3]


def test_concurrent_imports_of_one_name_get_distinct_versions(
    ingestion_settings: Settings, sync_engine: Engine, submit_job: Submit
) -> None:
    job_ids = [submit_job(TINY, _options("race")) for _ in range(4)]
    barrier = threading.Barrier(len(job_ids))

    def run(job_id: uuid.UUID) -> None:
        barrier.wait()
        IngestionPipeline(sync_engine, ingestion_settings).run(job_id)

    threads = [threading.Thread(target=run, args=(job_id,)) for job_id in job_ids]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    assert _versions(sync_engine, "race") == [1, 2, 3, 4]


# --- F-04: the Celery task ------------------------------------------------------------


@pytest.fixture
def task_env(
    monkeypatch: pytest.MonkeyPatch, sync_engine: Engine, ingestion_settings: Settings
) -> None:
    monkeypatch.setattr(tasks, "_engine", lambda: sync_engine)
    monkeypatch.setattr(tasks, "get_settings", lambda: ingestion_settings)


def _count_runs(monkeypatch: pytest.MonkeyPatch, run: Callable[..., Outcome]) -> list[uuid.UUID]:
    deliveries: list[uuid.UUID] = []

    def counted(self: IngestionPipeline, job_id: uuid.UUID) -> Outcome:
        deliveries.append(job_id)
        return run(self, job_id)

    monkeypatch.setattr(IngestionPipeline, "run", counted)
    return deliveries


def _delivery_budget() -> int:
    """The first delivery plus every retry Celery allows."""
    max_retries = tasks.run_ingestion.max_retries
    assert max_retries is not None
    return max_retries + 1


@pytest.mark.usefixtures("task_env")
def test_the_task_completes_a_job_and_skips_a_duplicate(submit_job: Submit) -> None:
    job_id = submit_job(TINY, _options("task"))

    first = tasks.run_ingestion.apply(args=(str(job_id),))
    duplicate = tasks.run_ingestion.apply(args=(str(job_id),))

    assert (first.get(), duplicate.get()) == ("completed", "skipped")


# Eager apply() replays a retry in-process at once (Celery re-applies the retry
# signature), so these tests count deliveries instead of waiting out countdowns.


@pytest.mark.usefixtures("task_env")
def test_a_busy_job_is_retried_after_the_lease_and_never_touched(
    submit_job: Submit,
    sync_engine: Engine,
    ingestion_settings: Settings,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    job_id = submit_job(TINY, _options("busy"))
    with sync_engine.begin() as connection:
        jobs.claim(connection, job_id, "other-worker", 300)
    deliveries = _count_runs(monkeypatch, IngestionPipeline.run)
    task_type = type(cast(Any, tasks.run_ingestion)._get_current_object())
    real_retry = task_type.retry
    countdowns: list[object] = []

    def spy(self: Any, *args: Any, **kwargs: Any) -> Any:
        countdowns.append(kwargs.get("countdown"))
        return real_retry(self, *args, **kwargs)

    monkeypatch.setattr(task_type, "retry", spy)

    result = tasks.run_ingestion.apply(args=(str(job_id),))

    budget = _delivery_budget()
    assert len(deliveries) == budget
    assert set(countdowns) == {ingestion_settings.ingestion_lease_seconds + 5}
    assert isinstance(result.result, MaxRetriesExceededError)
    job = _job(sync_engine, job_id)
    assert (job.lease_owner, job.attempts, job.status) == ("other-worker", 1, JobStatus.VALIDATING)


@pytest.mark.usefixtures("task_env")
def test_transient_errors_are_retried_until_the_budget_is_spent(
    submit_job: Submit, monkeypatch: pytest.MonkeyPatch
) -> None:
    job_id = submit_job(TINY, _options("transient"))

    def flaky(self: IngestionPipeline, job: uuid.UUID) -> Outcome:
        raise OperationalError("SELECT 1", {}, Exception("connection reset"))

    deliveries = _count_runs(monkeypatch, flaky)

    result = tasks.run_ingestion.apply(args=(str(job_id),))

    assert len(deliveries) == _delivery_budget()
    assert result.state == "FAILURE"
    assert isinstance(result.result, OperationalError)


@pytest.mark.usefixtures("task_env")
def test_a_transient_error_then_success_completes_the_job(
    submit_job: Submit, monkeypatch: pytest.MonkeyPatch
) -> None:
    job_id = submit_job(TINY, _options("recovered"))
    real_run = IngestionPipeline.run
    failures = iter([OperationalError("SELECT 1", {}, Exception("connection reset"))])

    def flaky_once(self: IngestionPipeline, job: uuid.UUID) -> Outcome:
        error = next(failures, None)
        if error is not None:
            raise error
        return real_run(self, job)

    deliveries = _count_runs(monkeypatch, flaky_once)

    assert tasks.run_ingestion.apply(args=(str(job_id),)).get() == "completed"
    assert len(deliveries) == 2


@pytest.mark.usefixtures("task_env")
def test_the_reconcile_task_hands_over_stuck_jobs(
    submit_job: Submit, monkeypatch: pytest.MonkeyPatch, ingestion_settings: Settings
) -> None:
    job_id = submit_job(TINY, _options("scheduled"))
    queue = RecordingQueue()
    monkeypatch.setattr(tasks, "CeleryJobQueue", lambda _app: queue)
    monkeypatch.setattr(
        tasks,
        "get_settings",
        lambda: ingestion_settings.model_copy(update={"reconcile_pending_seconds": 0}),
    )

    result = tasks.reconcile_ingestion.apply()

    assert result.get()["requeued_pending"] == 1
    assert queue.enqueued == [job_id]
