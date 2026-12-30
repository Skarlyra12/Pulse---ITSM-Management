"""What one attempt at a leased job logs and stores, for all six pipelines (TB-13).

The other test files assert outcomes and failure codes. These pin what they leave open: the
log events of an attempt with their fields and their order, the stored texts of
``attempts_exhausted`` and ``internal_error``, the exact stage names, and the retry options of
the run tasks. Every expected value was read from the pipelines as they were with one copy of
the runner each, so that the shared runner can be shown to change none of them.

Two differences between ingestion and the other three are pinned as they are (TB-13, D-2 and
D-3): what is logged after an unexpected error, and what happens when the release after a
transient error fails too. The fifth pipeline, conformance checking, came after the shared runner
(ADR-0046) and behaves as the three do. So does the sixth, of organisational analyses and SLA
evaluations (ADR-0050), which has two kinds of job: each is a subject of its own.
"""

import asyncio
import logging
import uuid
from collections.abc import Awaitable, Callable, Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest
import structlog
from sqlalchemy import Engine, update
from sqlalchemy.exc import InterfaceError, OperationalError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Session
from test_discovery import (  # noqa: F401  # fixtures and helpers shared with discovery
    MAPPING,
    SYNTHETIC,
    RecordingQueue,
    import_dataset,
)

from pulse.config import Settings
from pulse.database import create_engine as create_async_engine
from pulse.database import create_sessionmaker
from pulse.leasing import LeasedJobs, Outcome
from pulse.modules.analytics import jobs as analytics_jobs
from pulse.modules.analytics import service as analytics_service
from pulse.modules.analytics import tasks as analytics_tasks
from pulse.modules.analytics.engine import AnalyticsConfig
from pulse.modules.analytics.models import AnalyticsJob
from pulse.modules.analytics.pipeline import AnalyticsFailedError, AnalyticsPipeline
from pulse.modules.conformance import jobs as conformance_jobs
from pulse.modules.conformance import service as conformance_service
from pulse.modules.conformance import tasks as conformance_tasks
from pulse.modules.conformance.models import ConformanceJob
from pulse.modules.conformance.pipeline import ConformanceFailedError, ConformancePipeline
from pulse.modules.discovery import jobs as discovery_jobs
from pulse.modules.discovery import service as discovery_service
from pulse.modules.discovery import tasks as discovery_tasks
from pulse.modules.discovery.engine import DiscoveryConfig, Projection
from pulse.modules.discovery.models import DiscoveryJob
from pulse.modules.discovery.pipeline import DiscoveryFailedError, DiscoveryPipeline
from pulse.modules.ingestion import jobs as ingestion_jobs
from pulse.modules.ingestion import tasks as ingestion_tasks
from pulse.modules.ingestion.models import IngestionJob
from pulse.modules.ingestion.pipeline import IngestionFailedError, IngestionPipeline
from pulse.modules.organization import jobs as organization_jobs
from pulse.modules.organization import service as organization_service
from pulse.modules.organization import tasks as organization_tasks
from pulse.modules.organization.models import OrganizationJob
from pulse.modules.organization.pipeline import OrganizationFailedError, OrganizationPipeline
from pulse.modules.variants import jobs as variants_jobs
from pulse.modules.variants import service as variants_service
from pulse.modules.variants import tasks as variants_tasks
from pulse.modules.variants.models import VariantJob
from pulse.modules.variants.pipeline import VariantFailedError, VariantPipeline
from pulse.observability import configure_logging

pytestmark = pytest.mark.integration

TINY = SYNTHETIC / "itsm-tiny" / "events.csv"
LIFECYCLE_PAIRS = SYNTHETIC / "analytics-fixtures" / "lifecycle-pairs" / "events.csv"
LIFECYCLE_MAPPING = {**MAPPING, "resource": "resource"}
REFERENCE_MODEL = SYNTHETIC / "reference-models" / "itsm.json"
SLA_RULE = SYNTHETIC / "sla-fixtures" / "tiny" / "rule-all-within-3h.json"

Entry = list[tuple[str, Any]]


@dataclass(frozen=True)
class Subject:
    """One pipeline, and what it is expected to log and store."""

    name: str  # the prefix of its log events; its logger is ``pulse.<name>``
    pipeline: type[Any]
    row: type[Any]
    failure: type[Exception]
    claim: Callable[..., Any]
    max_attempts: int
    exhausted: str
    unexpected_event: str
    internal_detail: str
    context: tuple[tuple[str, Any], ...]  # bound between ``job_id`` and ``attempt``
    logs_the_outcome_of_an_unexpected_error: bool  # D-2
    logs_a_failed_release: bool  # D-3
    pending: Callable[[], uuid.UUID]  # a new job that nothing has run


def _requested(
    settings: Settings, request: Callable[[AsyncSession], Awaitable[tuple[Any, bool]]]
) -> uuid.UUID:
    """The ID of a job requested through a module's service, as the API would."""

    async def run() -> uuid.UUID:
        engine = create_async_engine(settings)
        try:
            async with create_sessionmaker(engine)() as session:
                job, _ = await request(session)
                job_id: uuid.UUID = job.id
                return job_id
        finally:
            await engine.dispose()

    return asyncio.run(run())


@pytest.fixture(
    params=["ingestion", "discovery", "analytics", "variants", "conformance", "organization", "sla"]
)
def subject(
    request: pytest.FixtureRequest,
    sync_engine: Engine,
    ingestion_settings: Settings,
    submit_job: Callable[..., uuid.UUID],
    import_dataset: Callable[..., uuid.UUID],  # noqa: F811
) -> Subject:
    settings = ingestion_settings

    def pending_import() -> uuid.UUID:
        return submit_job(TINY, {"dataset_name": "parity", "mapping": MAPPING})

    def discovery_of(path: Path, mapping: dict[str, str]) -> uuid.UUID:
        dataset = import_dataset(path, "parity", mapping)
        config = DiscoveryConfig(Projection("activity_lifecycle"))

        async def request(session: AsyncSession) -> tuple[Any, bool]:
            return await discovery_service.request_discovery(
                session, settings, RecordingQueue(), dataset, config
            )

        return _requested(settings, request)

    def pending_discovery() -> uuid.UUID:
        return discovery_of(TINY, MAPPING)

    def pending_analytics() -> uuid.UUID:
        discovery = discovery_of(LIFECYCLE_PAIRS, LIFECYCLE_MAPPING)
        assert DiscoveryPipeline(sync_engine, settings).run(discovery) is Outcome.COMPLETED
        with Session(sync_engine) as session:
            model = session.get_one(DiscoveryJob, discovery).model_id
        assert model is not None

        async def request(session: AsyncSession) -> tuple[Any, bool]:
            return await analytics_service.request_analytics(
                session, settings, RecordingQueue(), model, AnalyticsConfig()
            )

        return _requested(settings, request)

    def pending_grouping() -> uuid.UUID:
        dataset = import_dataset(TINY, "parity", MAPPING)

        async def request(session: AsyncSession) -> tuple[Any, bool]:
            return await variants_service.request_grouping(
                session, settings, RecordingQueue(), dataset
            )

        return _requested(settings, request)

    def pending_check() -> uuid.UUID:
        dataset = import_dataset(TINY, "parity", MAPPING)

        async def request(session: AsyncSession) -> tuple[Any, bool]:
            detail, _ = await conformance_service.import_model(
                session, settings, REFERENCE_MODEL.read_bytes()
            )
            return await conformance_service.request_check(
                session, settings, RecordingQueue(), dataset, detail.model.id
            )

        return _requested(settings, request)

    def pending_analysis() -> uuid.UUID:
        dataset = import_dataset(TINY, "parity", LIFECYCLE_MAPPING)

        async def request(session: AsyncSession) -> tuple[Any, bool]:
            return await organization_service.request_analysis(
                session, settings, RecordingQueue(), dataset
            )

        return _requested(settings, request)

    def pending_evaluation() -> uuid.UUID:
        dataset = import_dataset(TINY, "parity", LIFECYCLE_MAPPING)

        async def request(session: AsyncSession) -> tuple[Any, bool]:
            detail, _ = await organization_service.import_rule(
                session, settings, SLA_RULE.read_bytes()
            )
            return await organization_service.request_evaluation(
                session, settings, RecordingQueue(), dataset, detail.rule.id
            )

        return _requested(settings, request)

    def organization_subject(kind: str, pending: Callable[[], uuid.UUID]) -> Subject:
        return Subject(
            name="organization",
            pipeline=OrganizationPipeline,
            row=OrganizationJob,
            failure=OrganizationFailedError,
            claim=organization_jobs.claim,
            max_attempts=settings.organization_max_attempts,
            exhausted="the computation was attempted 3 times without finishing",
            unexpected_event="unexpected_error",
            internal_detail="an unexpected error occurred; quote the job ID",
            context=(("kind", kind),),
            logs_the_outcome_of_an_unexpected_error=True,
            logs_a_failed_release=False,
            pending=pending,
        )

    subjects = {
        "organization": organization_subject("organization", pending_analysis),
        "sla": organization_subject("sla", pending_evaluation),
        "ingestion": Subject(
            name="ingestion",
            pipeline=IngestionPipeline,
            row=IngestionJob,
            failure=IngestionFailedError,
            claim=ingestion_jobs.claim,
            max_attempts=settings.ingestion_max_attempts,
            exhausted="the import was attempted 3 times without finishing",
            unexpected_event="internal_error",
            internal_detail="an unexpected error occurred; quote the job ID when reporting",
            context=(),
            logs_the_outcome_of_an_unexpected_error=False,
            logs_a_failed_release=True,
            pending=pending_import,
        ),
        "discovery": Subject(
            name="discovery",
            pipeline=DiscoveryPipeline,
            row=DiscoveryJob,
            failure=DiscoveryFailedError,
            claim=discovery_jobs.claim,
            max_attempts=settings.discovery_max_attempts,
            exhausted="discovery was attempted 3 times without finishing",
            unexpected_event="unexpected_error",
            internal_detail="an unexpected error occurred; quote the job ID",
            context=(),
            logs_the_outcome_of_an_unexpected_error=True,
            logs_a_failed_release=False,
            pending=pending_discovery,
        ),
        "analytics": Subject(
            name="analytics",
            pipeline=AnalyticsPipeline,
            row=AnalyticsJob,
            failure=AnalyticsFailedError,
            claim=analytics_jobs.claim,
            max_attempts=settings.analytics_max_attempts,
            exhausted="analytics was attempted 3 times without finishing",
            unexpected_event="unexpected_error",
            internal_detail="an unexpected error occurred; quote the job ID",
            context=(),
            logs_the_outcome_of_an_unexpected_error=True,
            logs_a_failed_release=False,
            pending=pending_analytics,
        ),
        "variants": Subject(
            name="variants",
            pipeline=VariantPipeline,
            row=VariantJob,
            failure=VariantFailedError,
            claim=variants_jobs.claim,
            max_attempts=settings.variants_max_attempts,
            exhausted="the computation was attempted 3 times without finishing",
            unexpected_event="unexpected_error",
            internal_detail="an unexpected error occurred; quote the job ID",
            context=(("kind", "grouping"),),
            logs_the_outcome_of_an_unexpected_error=True,
            logs_a_failed_release=False,
            pending=pending_grouping,
        ),
        "conformance": Subject(
            name="conformance",
            pipeline=ConformancePipeline,
            row=ConformanceJob,
            failure=ConformanceFailedError,
            claim=conformance_jobs.claim,
            max_attempts=settings.conformance_max_attempts,
            exhausted="the check was attempted 3 times without finishing",
            unexpected_event="unexpected_error",
            internal_detail="an unexpected error occurred; quote the job ID",
            context=(),
            logs_the_outcome_of_an_unexpected_error=True,
            logs_a_failed_release=False,
            pending=pending_check,
        ),
    }
    return subjects[request.param]


class _Recorder(logging.Handler):
    """Keeps every event of one logger as structlog built it, without its timestamp."""

    def __init__(self) -> None:
        super().__init__(level=logging.DEBUG)
        self.seen: list[Entry] = []

    def emit(self, record: logging.LogRecord) -> None:
        message: object = record.msg
        if isinstance(message, dict):
            entry = [(key, value) for key, value in message.items() if key != "timestamp"]
            self.seen.append(entry)
        else:  # not a structlog event: kept, so that it fails the comparison
            self.seen.append([("event", record.getMessage())])


@pytest.fixture
def seen(subject: Subject, ingestion_settings: Settings) -> Iterator[list[Entry]]:
    """The events the subject's logger receives, in order.

    The application's own logging configuration is applied first, so that the events take the
    route they take in a worker, whatever an earlier test left configured.
    """
    configure_logging(level="INFO", log_format=ingestion_settings.log_format)
    structlog.contextvars.clear_contextvars()
    recorder = _Recorder()
    target = logging.getLogger(f"pulse.{subject.name}")
    target.addHandler(recorder)
    yield recorder.seen
    target.removeHandler(recorder)


def _entry(
    subject: Subject,
    event: str,
    level: str,
    job_id: uuid.UUID,
    attempt: int | None = None,
    **fields: Any,
) -> Entry:
    """One expected event. With an attempt it comes from the logger bound to that attempt."""
    bound: Entry = [("job_id", str(job_id))]
    if attempt is not None:
        bound += [*subject.context, ("attempt", attempt)]
    return [
        *bound,
        *fields.items(),
        ("event", f"{subject.name}.{event}"),
        ("logger", f"pulse.{subject.name}"),
        ("level", level),
    ]


def _row(engine: Engine, subject: Subject, job_id: uuid.UUID) -> Any:
    with Session(engine) as session:
        return session.get_one(subject.row, job_id)


def _take_over(engine: Engine, subject: Subject, job_id: uuid.UUID) -> None:
    """Another worker owns the job from now on."""
    with engine.begin() as connection:
        connection.execute(
            update(subject.row).where(subject.row.id == job_id).values(lease_owner="worker-b")
        )


def _attempt(
    subject: Subject, engine: Engine, settings: Settings, process: Callable[[Any, Any], None]
) -> Any:
    """The subject's pipeline, with ``process`` in place of its own work."""
    name = f"Patched{subject.pipeline.__name__}"
    return type(name, (subject.pipeline,), {"_process": process})(engine, settings)


def _transient() -> OperationalError:
    return OperationalError("SELECT 1", {}, Exception("connection reset"))


# --- the events of an attempt ----------------------------------------------------------------


def test_a_completed_attempt_and_a_duplicate_delivery_log_these_events(
    subject: Subject, seen: list[Entry], sync_engine: Engine, ingestion_settings: Settings
) -> None:
    job_id = subject.pending()
    pipeline = subject.pipeline(sync_engine, ingestion_settings)

    assert pipeline.run(job_id) is Outcome.COMPLETED
    assert seen == [
        _entry(subject, "claimed", "info", job_id, 1),
        _entry(subject, "completed", "info", job_id, 1),
    ]

    seen.clear()
    assert pipeline.run(job_id) is Outcome.SKIPPED
    assert seen == [_entry(subject, "skipped", "info", job_id)]


def test_a_delivery_for_a_job_that_another_attempt_holds_logs_busy(
    subject: Subject, seen: list[Entry], sync_engine: Engine, ingestion_settings: Settings
) -> None:
    job_id = subject.pending()
    with sync_engine.begin() as connection:
        assert subject.claim(connection, job_id, "worker-b", 300) is not None

    assert subject.pipeline(sync_engine, ingestion_settings).run(job_id) is Outcome.BUSY
    assert seen == [_entry(subject, "busy", "info", job_id)]


def test_an_exhausted_job_ends_as_failed_with_this_text(
    subject: Subject, seen: list[Entry], sync_engine: Engine, ingestion_settings: Settings
) -> None:
    job_id = subject.pending()
    table = subject.row
    with sync_engine.begin() as connection:
        connection.execute(
            update(table).where(table.id == job_id).values(attempts=subject.max_attempts)
        )

    assert subject.pipeline(sync_engine, ingestion_settings).run(job_id) is Outcome.FAILED

    attempt = subject.max_attempts + 1
    assert seen == [
        _entry(subject, "claimed", "info", job_id, attempt),
        _entry(subject, "failed", "info", job_id, attempt, code="attempts_exhausted"),
    ]
    row = _row(sync_engine, subject, job_id)
    assert (row.status, row.attempts) == ("failed", attempt)
    assert (row.error_code, row.error_detail) == ("attempts_exhausted", subject.exhausted)


def test_an_attempt_that_lost_its_lease_at_work_logs_that_and_writes_nothing(
    subject: Subject, seen: list[Entry], sync_engine: Engine, ingestion_settings: Settings
) -> None:
    job_id = subject.pending()

    def process(self: Any, job: Any) -> None:
        _take_over(sync_engine, subject, job_id)
        subject.pipeline._process(self, job)  # its first write is fenced

    outcome = _attempt(subject, sync_engine, ingestion_settings, process).run(job_id)

    assert outcome is Outcome.SKIPPED
    assert seen == [
        _entry(subject, "claimed", "info", job_id, 1),
        _entry(subject, "lease_lost", "warning", job_id, 1),
    ]
    row = _row(sync_engine, subject, job_id)
    assert (row.lease_owner, row.error_code, row.error_detail) == ("worker-b", None, None)


def test_a_failure_after_the_lease_was_lost_is_logged_as_a_lost_lease(
    subject: Subject, seen: list[Entry], sync_engine: Engine, ingestion_settings: Settings
) -> None:
    job_id = subject.pending()

    def process(self: Any, job: Any) -> None:
        _take_over(sync_engine, subject, job_id)
        raise subject.failure("dataset_not_found", "the dataset no longer exists")

    outcome = _attempt(subject, sync_engine, ingestion_settings, process).run(job_id)

    assert outcome is Outcome.SKIPPED
    assert seen == [
        _entry(subject, "claimed", "info", job_id, 1),
        _entry(subject, "lease_lost", "warning", job_id, 1),
    ]
    row = _row(sync_engine, subject, job_id)
    assert (row.lease_owner, row.error_code, row.error_detail) == ("worker-b", None, None)


def test_an_unexpected_error_fails_the_job_with_this_text(
    subject: Subject, seen: list[Entry], sync_engine: Engine, ingestion_settings: Settings
) -> None:
    job_id = subject.pending()

    def process(self: Any, job: Any) -> None:
        raise RuntimeError("boom")

    outcome = _attempt(subject, sync_engine, ingestion_settings, process).run(job_id)

    assert outcome is Outcome.FAILED
    expected = [
        _entry(subject, "claimed", "info", job_id, 1),
        _entry(subject, subject.unexpected_event, "error", job_id, 1, exc_info=True),
    ]
    if subject.logs_the_outcome_of_an_unexpected_error:
        expected.append(_entry(subject, "failed", "info", job_id, 1, code="internal_error"))
    assert seen == expected
    row = _row(sync_engine, subject, job_id)
    assert (row.status, row.error_code) == ("failed", "internal_error")
    assert row.error_detail == subject.internal_detail


def test_an_unexpected_error_after_the_lease_was_lost_writes_nothing(
    subject: Subject, seen: list[Entry], sync_engine: Engine, ingestion_settings: Settings
) -> None:
    job_id = subject.pending()

    def process(self: Any, job: Any) -> None:
        _take_over(sync_engine, subject, job_id)
        raise RuntimeError("boom")

    outcome = _attempt(subject, sync_engine, ingestion_settings, process).run(job_id)

    assert outcome is Outcome.SKIPPED
    expected = [
        _entry(subject, "claimed", "info", job_id, 1),
        _entry(subject, subject.unexpected_event, "error", job_id, 1, exc_info=True),
    ]
    if subject.logs_the_outcome_of_an_unexpected_error:
        expected.append(_entry(subject, "lease_lost", "warning", job_id, 1))
    assert seen == expected
    row = _row(sync_engine, subject, job_id)
    assert (row.lease_owner, row.error_code, row.error_detail) == ("worker-b", None, None)


def test_a_transient_error_is_logged_raised_again_and_the_job_released(
    subject: Subject, seen: list[Entry], sync_engine: Engine, ingestion_settings: Settings
) -> None:
    job_id = subject.pending()
    error = _transient()

    def process(self: Any, job: Any) -> None:
        raise error

    with pytest.raises(OperationalError) as raised:
        _attempt(subject, sync_engine, ingestion_settings, process).run(job_id)

    assert raised.value is error
    assert seen == [
        _entry(subject, "claimed", "info", job_id, 1),
        _entry(subject, "transient_error", "warning", job_id, 1, exc_info=True),
    ]

    seen.clear()  # released: the retry claims the job at once
    assert subject.pipeline(sync_engine, ingestion_settings).run(job_id) is Outcome.COMPLETED
    assert seen == [
        _entry(subject, "claimed", "info", job_id, 2),
        _entry(subject, "completed", "info", job_id, 2),
    ]


def test_a_release_that_fails_too_ends_as_it_does_today(
    subject: Subject,
    seen: list[Entry],
    sync_engine: Engine,
    ingestion_settings: Settings,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    job_id = subject.pending()
    first, second = _transient(), _transient()

    def process(self: Any, job: Any) -> None:
        raise first

    def refuse(self: LeasedJobs, connection: Any, job: uuid.UUID, lease: Any) -> None:
        raise second

    monkeypatch.setattr(LeasedJobs, "release", refuse)

    with pytest.raises(OperationalError) as raised:
        _attempt(subject, sync_engine, ingestion_settings, process).run(job_id)

    expected = [
        _entry(subject, "claimed", "info", job_id, 1),
        _entry(subject, "transient_error", "warning", job_id, 1, exc_info=True),
    ]
    if subject.logs_a_failed_release:  # ingestion: logged, and the first error is the one raised
        expected.append(_entry(subject, "release_failed", "warning", job_id))
    assert raised.value is (first if subject.logs_a_failed_release else second)
    assert seen == expected


# --- stage names -----------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("subject", "stages"),
    [
        (
            "discovery",
            {"retrieval_ms", "ordering_ms", "algorithm_ms", "serialization_ms", "persistence_ms"},
        ),
        (
            "analytics",
            {
                "retrieval_ms",
                "ordering_ms",
                "computation_ms",
                "aggregation_ms",
                "serialization_ms",
                "persistence_ms",
                "end_to_end_ms",
            },
        ),
        (
            "variants",
            {
                "retrieval_ms",
                "computation_ms",
                "verification_ms",
                "serialization_ms",
                "persistence_ms",
                "end_to_end_ms",
            },
        ),
        (
            "conformance",
            {
                "retrieval_ms",
                "model_ms",
                "forms_ms",
                "checks_ms",
                "alignments_ms",
                "verification_ms",
                "serialization_ms",
                "persistence_ms",
                "end_to_end_ms",
            },
        ),
        (
            "organization",
            {
                "retrieval_ms",
                "analysis_ms",
                "verification_ms",
                "serialization_ms",
                "persistence_ms",
                "end_to_end_ms",
            },
        ),
        (
            "sla",
            {
                "retrieval_ms",
                "rule_ms",
                "evaluation_ms",
                "verification_ms",
                "serialization_ms",
                "persistence_ms",
                "end_to_end_ms",
            },
        ),
    ],
    indirect=["subject"],
)
def test_a_completed_job_stores_exactly_these_stage_names(
    subject: Subject, stages: set[str], sync_engine: Engine, ingestion_settings: Settings
) -> None:
    job_id = subject.pending()

    assert subject.pipeline(sync_engine, ingestion_settings).run(job_id) is Outcome.COMPLETED
    assert set(_row(sync_engine, subject, job_id).timings) == stages


# --- the run tasks ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("tasks", "run", "name"),
    [
        (ingestion_tasks, "run_ingestion", "pulse.ingestion.run"),
        (discovery_tasks, "run_discovery", "pulse.discovery.run"),
        (analytics_tasks, "run_analytics", "pulse.analytics.run"),
        (variants_tasks, "run_variants", "pulse.variants.run"),
        (conformance_tasks, "run_conformance", "pulse.conformance.run"),
        (organization_tasks, "run_organization", "pulse.organization.run"),
    ],
)
def test_every_run_task_retries_transient_errors_with_these_options(
    tasks: Any, run: str, name: str
) -> None:
    task = getattr(tasks, run)
    assert task.name == name
    assert task.autoretry_for == (OperationalError, InterfaceError)
    assert (task.retry_backoff, task.retry_backoff_max) == (2, 60)
    assert task.retry_jitter is True
    assert task.max_retries == 5
