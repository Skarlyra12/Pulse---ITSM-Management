"""The ingestion pipeline against a real PostgreSQL: correctness, idempotency, safety."""

import dataclasses
import threading
import uuid
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import Engine, select, text
from sqlalchemy.exc import DBAPIError, OperationalError
from sqlalchemy.orm import Session

from pulse.config import Settings
from pulse.leasing import Outcome
from pulse.modules.event_logs.models import Dataset, DatasetState, Event
from pulse.modules.event_logs.service import DatasetWriter
from pulse.modules.ingestion.models import IngestionJob, IngestionRejection, JobStatus
from pulse.modules.ingestion.pipeline import IngestionPipeline, dataset_id_for
from pulse.modules.ingestion.uploads import staged_path

pytestmark = pytest.mark.integration

DATASETS = Path(__file__).resolve().parents[4] / "datasets" / "synthetic"
NEGATIVE_FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "negative"
TINY = DATASETS / "itsm-tiny"
CSV_MAPPING = {
    "case_id": "case_id",
    "activity": "activity",
    "timestamp": "timestamp",
    "resource": "resource",
    "lifecycle": "lifecycle",
    "attributes": ["priority", "category"],
}
XES_MAPPING = {
    "case_id": "case:concept:name",
    "activity": "concept:name",
    "timestamp": "time:timestamp",
    "resource": "org:resource",
    "lifecycle": "lifecycle:transition",
    "attributes": ["priority", "category"],
}
Submit = Callable[..., uuid.UUID]


def _options(name: str, mapping: dict[str, Any] | None = None, **extra: Any) -> dict[str, Any]:
    return {"dataset_name": name, "mapping": mapping or CSV_MAPPING, **extra}


def _job(engine: Engine, job_id: uuid.UUID) -> IngestionJob:
    with Session(engine) as session:
        job = session.get(IngestionJob, job_id)
        assert job is not None
        return job


def _events(engine: Engine, dataset_id: uuid.UUID) -> list[tuple[Any, ...]]:
    with engine.connect() as connection:
        rows = connection.execute(
            select(
                Event.source_sequence,
                Event.case_id,
                Event.activity,
                Event.timestamp,
                Event.resource,
                Event.lifecycle,
                Event.attributes,
            )
            .where(Event.dataset_id == dataset_id)
            .order_by(Event.source_sequence)
        )
        return [tuple(row) for row in rows]


def _datasets(engine: Engine) -> list[tuple[str, int | None, str]]:
    with Session(engine) as session:
        datasets = session.scalars(select(Dataset).order_by(Dataset.created_at, Dataset.version))
        return [(d.name, d.version, d.state.value) for d in datasets]


# --- correctness ------------------------------------------------------------------------


def test_the_same_log_in_csv_json_and_xes_imports_to_identical_events(
    sync_engine: Engine, ingestion_settings: Settings, submit_job: Submit
) -> None:
    pipeline = IngestionPipeline(sync_engine, ingestion_settings)
    imported = {}
    for fmt, mapping in (("csv", CSV_MAPPING), ("json", CSV_MAPPING), ("xes", XES_MAPPING)):
        job_id = submit_job(TINY / f"events.{fmt}", _options(f"tiny-{fmt}", mapping))
        assert pipeline.run(job_id) is Outcome.COMPLETED
        imported[fmt] = _events(sync_engine, dataset_id_for(job_id))

    assert imported["csv"] == imported["json"] == imported["xes"]
    # Hand-verified values from datasets/synthetic/itsm-tiny/README.md:
    events = imported["csv"]
    assert len(events) == 24
    assert len({e[1] for e in events}) == 4
    assert len({e[2] for e in events}) == 7
    assert sum(1 for e in events if e[4] is None) == 7
    assert sum(1 for e in events if "priority" not in e[6]) == 7
    assert events[0][3] == datetime(2026, 3, 2, 9, 0, tzinfo=UTC)
    assert max(e[3] for e in events) == datetime(2026, 3, 3, 17, 30, tzinfo=UTC)


def test_the_quality_report_matches_the_hand_verified_fixture(
    sync_engine: Engine, ingestion_settings: Settings, submit_job: Submit
) -> None:
    job_id = submit_job(TINY / "events.csv", _options("tiny"))
    IngestionPipeline(sync_engine, ingestion_settings).run(job_id)

    report = _job(sync_engine, job_id).report
    assert report is not None
    assert report["records_total"] == 24
    assert report["events_accepted"] == 24
    assert report["records_rejected"] == 0
    assert report["distinct_cases"] == 4
    assert report["distinct_activities"] == 7
    assert report["cases_with_repeated_activities"] == 2
    assert report["ambiguous_ordering"] == {"groups": 1, "events": 2, "samples": [[1, 2]]}
    assert report["cases_out_of_source_order"] == 1
    assert report["duplicate_candidates"]["groups"] == 0
    assert report["earliest_timestamp"] == "2026-03-02T09:00:00Z"
    assert report["latest_timestamp"] == "2026-03-03T17:30:00Z"
    assert report["source"]["sha256"] == _job(sync_engine, job_id).source_sha256


@pytest.mark.parametrize("fmt", ["csv", "json", "xes"])
@pytest.mark.parametrize("scenario", ["itsm", "o2c", "onboarding"])
def test_generated_scenarios_import_with_their_documented_properties(
    sync_engine: Engine, ingestion_settings: Settings, submit_job: Submit, scenario: str, fmt: str
) -> None:
    import json  # noqa: PLC0415

    directory = DATASETS / f"{scenario}-small"
    manifest = json.loads((directory / "manifest.json").read_text())
    mapping = manifest["mapping"]["xes" if fmt == "xes" else "csv_json"]
    job_id = submit_job(directory / f"events.{fmt}", _options(scenario, mapping))

    assert IngestionPipeline(sync_engine, ingestion_settings).run(job_id) is Outcome.COMPLETED
    report = _job(sync_engine, job_id).report
    expected = manifest["expected"]
    assert report is not None
    assert report["events_accepted"] == expected["events"]
    assert report["distinct_cases"] == expected["cases"]
    assert report["distinct_activities"] == expected["activities"]
    assert report["cases_with_repeated_activities"] == expected["cases_with_repeated_activities"]
    assert report["ambiguous_ordering"]["groups"] == expected["ambiguous_ordering_groups"]
    assert report["cases_out_of_source_order"] == expected["cases_out_of_source_order"]


def test_every_rejection_traces_to_its_source_record(
    sync_engine: Engine, ingestion_settings: Settings, submit_job: Submit
) -> None:
    mapping = {"case_id": "case_id", "activity": "activity", "timestamp": "timestamp",
               "resource": "resource", "lifecycle": "lifecycle"}  # fmt: skip
    job_id = submit_job(
        NEGATIVE_FIXTURES / "malformed.csv", _options("malformed", mapping, policy="permissive")
    )

    assert IngestionPipeline(sync_engine, ingestion_settings).run(job_id) is Outcome.COMPLETED
    with sync_engine.connect() as connection:
        rejections = connection.execute(
            select(
                IngestionRejection.source_sequence,
                IngestionRejection.reason,
                IngestionRejection.field,
            )
            .where(IngestionRejection.job_id == job_id)
            .order_by(IngestionRejection.source_sequence)
        ).all()
    assert [tuple(r) for r in rejections] == [
        (2, "missing_required_field", "case_id"),
        (3, "invalid_timestamp", "timestamp"),
        (4, "timestamp_without_timezone", "timestamp"),
        (5, "invalid_lifecycle", "lifecycle"),
        (6, "wrong_field_count", ""),
    ]
    events = _events(sync_engine, dataset_id_for(job_id))
    assert [e[0] for e in events] == [1, 7]
    report = _job(sync_engine, job_id).report
    assert report is not None
    assert (report["records_total"], report["events_accepted"], report["records_rejected"]) == (
        7,
        2,
        5,
    )


def test_strict_policy_publishes_nothing_but_keeps_the_report(
    sync_engine: Engine, ingestion_settings: Settings, submit_job: Submit
) -> None:
    mapping = {"case_id": "case_id", "activity": "activity", "timestamp": "timestamp"}
    job_id = submit_job(NEGATIVE_FIXTURES / "malformed.csv", _options("strict", mapping))

    assert IngestionPipeline(sync_engine, ingestion_settings).run(job_id) is Outcome.FAILED
    job = _job(sync_engine, job_id)
    assert (job.status, job.error_code) == (JobStatus.FAILED, "validation_failed")
    assert job.report is not None
    assert job.report["records_rejected"] == 4
    assert _datasets(sync_engine) == []
    assert not staged_path(ingestion_settings.upload_dir, job_id).exists()


@pytest.mark.parametrize(
    ("fixture", "code"),
    [
        ("xxe.xes", "xml_forbidden_construct"),
        ("billion-laughs.xes", "xml_forbidden_construct"),
        ("truncated.json", "malformed_json"),
    ],
)
def test_hostile_and_broken_files_fail_with_a_specific_code(
    sync_engine: Engine, ingestion_settings: Settings, submit_job: Submit, fixture: str, code: str
) -> None:
    job_id = submit_job(NEGATIVE_FIXTURES / fixture, _options("hostile", XES_MAPPING))

    assert IngestionPipeline(sync_engine, ingestion_settings).run(job_id) is Outcome.FAILED
    job = _job(sync_engine, job_id)
    assert job.error_code == code
    assert job.error_detail is not None
    assert "passwd" not in job.error_detail


# --- idempotency and concurrency ----------------------------------------------------------


def test_duplicate_delivery_is_a_no_op(
    sync_engine: Engine, ingestion_settings: Settings, submit_job: Submit
) -> None:
    job_id = submit_job(TINY / "events.csv", _options("once"))
    pipeline = IngestionPipeline(sync_engine, ingestion_settings)

    assert pipeline.run(job_id) is Outcome.COMPLETED
    assert pipeline.run(job_id) is Outcome.SKIPPED
    assert _datasets(sync_engine) == [("once", 1, "published")]


def test_concurrent_workers_cannot_both_process_a_job(
    sync_engine: Engine, ingestion_settings: Settings, submit_job: Submit
) -> None:
    job_id = submit_job(TINY / "events.csv", _options("race"))
    barrier = threading.Barrier(4)
    outcomes: list[Outcome] = []

    def worker(index: int) -> None:
        barrier.wait()
        outcomes.append(
            IngestionPipeline(sync_engine, ingestion_settings, owner=f"w{index}").run(job_id)
        )

    threads = [threading.Thread(target=worker, args=(i,)) for i in range(4)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    # One worker completes; the others find it busy (lease held) or already finished.
    assert outcomes.count(Outcome.COMPLETED) == 1
    assert set(outcomes) - {Outcome.COMPLETED} <= {Outcome.BUSY, Outcome.SKIPPED}
    assert _datasets(sync_engine) == [("race", 1, "published")]
    assert len(_events(sync_engine, dataset_id_for(job_id))) == 24


class _Crash(BaseException):
    """Simulates the worker process dying: no handler runs."""


class _CrashingWriter(DatasetWriter):
    def copy_events(self, connection: Any, dataset_id: uuid.UUID, rows: Any) -> int:
        raise _Crash


def test_a_crashed_attempt_is_recovered_without_duplicates(
    sync_engine: Engine, ingestion_settings: Settings, submit_job: Submit
) -> None:
    job_id = submit_job(TINY / "events.csv", _options("recovered"))
    with pytest.raises(_Crash):
        IngestionPipeline(sync_engine, ingestion_settings, writer=_CrashingWriter()).run(job_id)
    assert _job(sync_engine, job_id).status is JobStatus.PROCESSING
    assert _datasets(sync_engine) == [("recovered", None, "staging")]

    # A live lease blocks a second worker, which reports BUSY so the task retries later...
    assert IngestionPipeline(sync_engine, ingestion_settings).run(job_id) is Outcome.BUSY
    # ...until it expires, as it does when the crashed worker never renews it.
    with sync_engine.begin() as connection:
        connection.execute(
            text("UPDATE ingestion_job SET lease_expires_at = now() - interval '1 second'")
        )
    assert IngestionPipeline(sync_engine, ingestion_settings).run(job_id) is Outcome.COMPLETED

    job = _job(sync_engine, job_id)
    assert job.attempts == 2
    assert _datasets(sync_engine) == [("recovered", 1, "published")]
    assert len(_events(sync_engine, dataset_id_for(job_id))) == 24


class _FlakyWriter(DatasetWriter):
    def create_staging(self, connection: Any, dataset: Any) -> None:
        raise OperationalError("SELECT 1", {}, Exception("connection reset"))


def test_transient_errors_release_the_lease_for_an_immediate_retry(
    sync_engine: Engine, ingestion_settings: Settings, submit_job: Submit
) -> None:
    job_id = submit_job(TINY / "events.csv", _options("transient"))
    with pytest.raises(OperationalError):
        IngestionPipeline(sync_engine, ingestion_settings, writer=_FlakyWriter()).run(job_id)

    assert IngestionPipeline(sync_engine, ingestion_settings).run(job_id) is Outcome.COMPLETED
    assert _job(sync_engine, job_id).attempts == 2


def test_attempts_are_bounded(
    sync_engine: Engine, ingestion_settings: Settings, submit_job: Submit
) -> None:
    job_id = submit_job(TINY / "events.csv", _options("exhausted"))
    with sync_engine.begin() as connection:
        connection.execute(
            text("UPDATE ingestion_job SET attempts = :n"),
            {"n": ingestion_settings.ingestion_max_attempts},
        )

    assert IngestionPipeline(sync_engine, ingestion_settings).run(job_id) is Outcome.FAILED
    assert _job(sync_engine, job_id).error_code == "attempts_exhausted"


class _FailingPublisher(DatasetWriter):
    def publish(self, connection: Any, dataset_id: uuid.UUID) -> Any:
        super().publish(connection, dataset_id)  # the dataset becomes visible in-transaction...
        raise RuntimeError("boom")  # ...and the transaction must roll that back


def test_a_failed_publication_rolls_back_and_cleans_up(
    sync_engine: Engine, ingestion_settings: Settings, submit_job: Submit
) -> None:
    job_id = submit_job(TINY / "events.csv", _options("rollback"))

    outcome = IngestionPipeline(sync_engine, ingestion_settings, writer=_FailingPublisher()).run(
        job_id
    )

    assert outcome is Outcome.FAILED
    assert _job(sync_engine, job_id).error_code == "internal_error"
    assert _datasets(sync_engine) == []
    with sync_engine.connect() as connection:
        assert connection.scalar(text("SELECT count(*) FROM event")) == 0


# --- datasets: versions and immutability -------------------------------------------------


def test_reimporting_a_name_creates_a_new_version(
    sync_engine: Engine, ingestion_settings: Settings, submit_job: Submit
) -> None:
    pipeline = IngestionPipeline(sync_engine, ingestion_settings)
    for _ in range(2):
        pipeline.run(submit_job(TINY / "events.csv", _options("incidents")))

    assert _datasets(sync_engine) == [("incidents", 1, "published"), ("incidents", 2, "published")]


def test_published_data_cannot_be_modified(
    sync_engine: Engine, ingestion_settings: Settings, submit_job: Submit
) -> None:
    job_id = submit_job(TINY / "events.csv", _options("frozen"))
    IngestionPipeline(sync_engine, ingestion_settings).run(job_id)

    for statement in (
        "UPDATE event SET activity = 'Tampered'",
        "UPDATE dataset SET name = 'renamed'",
    ):
        with pytest.raises(DBAPIError, match="immutable"), sync_engine.begin() as connection:
            connection.execute(text(statement))

    with sync_engine.begin() as connection:  # deletion (local mode) remains possible
        connection.execute(text("DELETE FROM dataset"))
        assert connection.scalar(text("SELECT count(*) FROM event")) == 0


def test_staging_data_is_invisible(sync_engine: Engine) -> None:
    with sync_engine.begin() as connection:
        connection.execute(
            text(
                "INSERT INTO dataset (id, name, state, source_filename, source_format, "
                "source_sha256, source_bytes, ingestion_settings, parser_version) VALUES "
                "(gen_random_uuid(), 'x', 'staging', 'f', 'csv', '', 0, '{}', 'p')"
            )
        )
    with sync_engine.connect() as connection:
        published = connection.scalar(
            select(Dataset.id).where(Dataset.state == DatasetState.PUBLISHED)
        )
    assert published is None


def test_staged_uploads_are_removed_when_jobs_finish(
    sync_engine: Engine, ingestion_settings: Settings, submit_job: Submit
) -> None:
    ok = submit_job(TINY / "events.csv", _options("ok"))
    bad = submit_job(NEGATIVE_FIXTURES / "xxe.xes", _options("bad", XES_MAPPING))
    pipeline = IngestionPipeline(sync_engine, ingestion_settings)
    pipeline.run(ok)
    pipeline.run(bad)

    assert not any(Path(ingestion_settings.upload_dir).iterdir())


# --- review regressions ------------------------------------------------------------------


class _HijackedPipeline(IngestionPipeline):
    """Another worker takes the job over mid-load; then this worker hits an error.

    The takeover lands between transactions, after loading: inside one, the renewal at its
    start holds the job row, so a takeover would have to wait for it to end.
    """

    def _heartbeat(self, job: Any, records: int) -> None:
        with self.engine.connect() as connection:
            status = connection.scalar(select(IngestionJob.status).where(IngestionJob.id == job.id))
        if status is not JobStatus.PROCESSING:
            super()._heartbeat(job, records)
            return
        with self.engine.begin() as other:
            other.execute(text("UPDATE ingestion_job SET lease_owner = 'new-owner'"))
        raise RuntimeError("worker failed after losing its lease")


def test_a_worker_that_lost_its_lease_leaves_the_new_owners_work_alone(
    sync_engine: Engine, ingestion_settings: Settings, submit_job: Submit
) -> None:
    job_id = submit_job(TINY / "events.csv", _options("hijacked"))

    outcome = _HijackedPipeline(sync_engine, ingestion_settings).run(job_id)

    assert outcome is Outcome.SKIPPED
    job = _job(sync_engine, job_id)
    assert (job.status, job.lease_owner) == (JobStatus.PROCESSING, "new-owner")
    assert _datasets(sync_engine) == [("hijacked", None, "staging")]  # not discarded
    assert staged_path(ingestion_settings.upload_dir, job_id).exists()  # not removed


def test_a_staged_file_that_changed_is_refused(
    sync_engine: Engine, ingestion_settings: Settings, submit_job: Submit
) -> None:
    job_id = submit_job(TINY / "events.csv", _options("tampered"))
    staged = staged_path(ingestion_settings.upload_dir, job_id)
    staged.write_bytes(staged.read_bytes() + b"INC-9,Injected,2026-03-02T09:00:00+00:00,,,,\n")

    assert IngestionPipeline(sync_engine, ingestion_settings).run(job_id) is Outcome.FAILED
    assert _job(sync_engine, job_id).error_code == "source_changed"


class _MiscountingWriter(DatasetWriter):
    def publish(self, connection: Any, dataset_id: uuid.UUID) -> Any:
        stats = super().publish(connection, dataset_id)
        return dataclasses.replace(stats, event_count=stats.event_count + 1)


def test_publication_refuses_counts_that_disagree_with_the_report(
    sync_engine: Engine, ingestion_settings: Settings, submit_job: Submit
) -> None:
    job_id = submit_job(TINY / "events.csv", _options("miscounted"))

    outcome = IngestionPipeline(sync_engine, ingestion_settings, writer=_MiscountingWriter()).run(
        job_id
    )

    assert outcome is Outcome.FAILED
    assert _job(sync_engine, job_id).error_code == "internal_error"
    assert _datasets(sync_engine) == []


def test_no_event_can_be_added_to_a_published_dataset(
    sync_engine: Engine, ingestion_settings: Settings, submit_job: Submit
) -> None:
    job_id = submit_job(TINY / "events.csv", _options("closed"))
    IngestionPipeline(sync_engine, ingestion_settings).run(job_id)

    with pytest.raises(DBAPIError, match="immutable"), sync_engine.begin() as connection:
        connection.execute(
            text(
                "INSERT INTO event (event_id, dataset_id, source_sequence, case_id, activity, "
                "timestamp) VALUES (gen_random_uuid(), :d, 999, 'X', 'Y', now())"
            ),
            {"d": dataset_id_for(job_id)},
        )


def test_one_out_of_range_timestamp_is_a_rejection_not_a_failed_import(
    sync_engine: Engine, ingestion_settings: Settings, submit_job: Submit, tmp_path: Path
) -> None:
    source = tmp_path / "edge.csv"
    source.write_text(
        "case_id,activity,timestamp\n"
        "C1,Start,2026-03-02T09:00:00+00:00\n"
        "C1,Ancient,0001-01-01T00:00:00+05:00\n"
        "C1,End,9999-12-31T23:59:59-05:00\n"
    )
    mapping = {"case_id": "case_id", "activity": "activity", "timestamp": "timestamp"}
    job_id = submit_job(source, _options("edge", mapping, policy="permissive"))

    assert IngestionPipeline(sync_engine, ingestion_settings).run(job_id) is Outcome.COMPLETED
    report = _job(sync_engine, job_id).report
    assert report is not None
    assert report["rejections_by_reason"] == {"invalid_timestamp": 2}


def test_canonical_order_is_byte_order_whatever_the_server_locale(
    sync_engine: Engine, ingestion_settings: Settings, submit_job: Submit, tmp_path: Path
) -> None:
    source = tmp_path / "order.csv"
    source.write_text(
        "case_id,activity,timestamp\n"
        "b,A,2026-03-02T09:00:00+00:00\nB,A,2026-03-02T09:00:00+00:00\n"
        "a,A,2026-03-02T09:00:00+00:00\nÄ,A,2026-03-02T09:00:00+00:00\n"
    )
    mapping = {"case_id": "case_id", "activity": "activity", "timestamp": "timestamp"}
    job_id = submit_job(source, _options("order", mapping))
    IngestionPipeline(sync_engine, ingestion_settings).run(job_id)

    with sync_engine.connect() as connection:
        cases = connection.scalars(
            select(Event.case_id).order_by(Event.case_id, Event.timestamp, Event.source_sequence)
        ).all()
    assert cases == sorted(["b", "B", "a", "Ä"])  # Python sorts by code point: B, a, b, Ä
