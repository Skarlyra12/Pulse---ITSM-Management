"""The ingestion pipeline: one attempt at turning a staged upload into a dataset.

Guarantees (ADR-0015):

* **Idempotent.** The dataset ID is derived from the job ID, and every attempt first
  discards leftovers of earlier attempts. Running the same job twice, or after a crash,
  yields one dataset.
* **Exclusive.** Work starts with an atomic claim and continues only while this worker
  holds the lease. A worker that lost its lease stops without writing.
* **All or nothing.** Events are loaded into an invisible *staging* dataset. Publication
  (dataset made visible, job completed, counts cross-checked) is one transaction.
* **Classified failures.** Problems with the input fail the job with a stable code.
  Transient infrastructure errors are re-raised for Celery to retry. Anything else fails
  the job as ``internal_error`` and is logged.
"""

import hashlib
import os
import socket
import uuid
from dataclasses import dataclass, field
from enum import StrEnum
from itertools import islice
from pathlib import Path
from typing import Any

import polars as pl
import structlog
from sqlalchemy import Connection, Engine
from sqlalchemy.exc import InterfaceError, OperationalError

from pulse.config import Settings
from pulse.modules.event_logs.service import DatasetWriter, SourceFormat, StagingDataset
from pulse.modules.ingestion import jobs, uploads
from pulse.modules.ingestion.jobs import ClaimedJob, LeaseLostError
from pulse.modules.ingestion.models import JobStatus
from pulse.modules.ingestion.normalize import CanonicalEvent, Normalizer, Rejection, Warnings
from pulse.modules.ingestion.quality import (
    EventFrameBuilder,
    QualityReport,
    ReportSource,
    build_report,
)
from pulse.modules.ingestion.sources import (
    PARSER_VERSION,
    Limits,
    SourceError,
    detect_format,
    iter_records,
    open_head,
    source_fields,
)

logger = structlog.get_logger("pulse.ingestion")

DATASET_NAMESPACE = uuid.UUID("6f1c3f4e-6a3b-4c2e-9a51-7b1d0c9e2f10")
TRANSIENT_ERRORS = (OperationalError, InterfaceError)
HEARTBEAT_RECORDS = 10_000
COPY_BATCH = 50_000


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(1 << 20):
            digest.update(chunk)
    return digest.hexdigest()


def dataset_id_for(job_id: uuid.UUID) -> uuid.UUID:
    return uuid.uuid5(DATASET_NAMESPACE, str(job_id))


class Outcome(StrEnum):
    COMPLETED = "completed"
    FAILED = "failed"
    SKIPPED = "skipped"  # nothing to do: finished already, or this worker lost the lease
    BUSY = "busy"  # another worker holds a live lease; try again after it expires


@dataclass
class IngestionFailedError(Exception):
    code: str
    detail: str
    report: QualityReport | None = None
    rejections: list[Rejection] = field(default_factory=list)


@dataclass
class _Validated:
    events: pl.DataFrame
    rejections: list[Rejection]
    records_total: int
    warnings: Warnings
    source_format: SourceFormat


class IngestionPipeline:
    def __init__(
        self,
        engine: Engine,
        settings: Settings,
        *,
        owner: str | None = None,
        writer: DatasetWriter | None = None,
    ) -> None:
        self.engine = engine
        self.settings = settings
        self.owner = owner or f"{socket.gethostname()}:{os.getpid()}:{uuid.uuid4().hex[:8]}"
        self.writer = writer or DatasetWriter()

    # --- entry point ----------------------------------------------------------------------

    def run(self, job_id: uuid.UUID) -> Outcome:
        with self.engine.begin() as connection:
            job = jobs.claim(connection, job_id, self.owner, self.settings.ingestion_lease_seconds)
        if job is None:
            with self.engine.connect() as connection:
                busy = jobs.is_in_progress(connection, job_id)
            logger.info("ingestion.busy" if busy else "ingestion.skipped", job_id=str(job_id))
            return Outcome.BUSY if busy else Outcome.SKIPPED
        log = logger.bind(job_id=str(job_id), attempt=job.attempts)
        log.info("ingestion.claimed")
        try:
            if job.attempts > self.settings.ingestion_max_attempts:
                raise IngestionFailedError(
                    "attempts_exhausted",
                    f"the import was attempted {job.attempts - 1} times without finishing",
                )
            self._process(job)
        except IngestionFailedError as failure:
            if not self._fail(job, failure):
                log.warning("ingestion.lease_lost")
                return Outcome.SKIPPED
            log.info("ingestion.failed", code=failure.code)
            return Outcome.FAILED
        except LeaseLostError:
            log.warning("ingestion.lease_lost")
            return Outcome.SKIPPED
        except TRANSIENT_ERRORS:
            log.warning("ingestion.transient_error", exc_info=True)
            self._release(job)
            raise
        except Exception:
            log.exception("ingestion.internal_error")
            failed = self._fail(
                job,
                IngestionFailedError(
                    "internal_error",
                    "an unexpected error occurred; quote the job ID when reporting",
                ),
            )
            return Outcome.FAILED if failed else Outcome.SKIPPED
        log.info("ingestion.completed")
        return Outcome.COMPLETED

    # --- stages ---------------------------------------------------------------------------

    def _process(self, job: ClaimedJob) -> None:
        # Fencing: every transaction that writes job or staging data starts by renewing the
        # lease. The renewal fails unless this attempt still owns the job, and it locks the
        # job row, so a newer attempt cannot claim it until the transaction ends.
        dataset_id = dataset_id_for(job.id)
        with self.engine.begin() as connection:  # leftovers of an interrupted attempt
            self._renew(connection, job)
            self.writer.discard_staging(connection, dataset_id)

        validated = self._validate(job)
        report = self._report(job, validated)
        self._heartbeat(job, validated.records_total)
        if validated.rejections and job.options.policy == "strict":
            raise IngestionFailedError(
                "validation_failed",
                f"{report.records_rejected} record(s) were rejected under the strict policy",
                report,
                validated.rejections,
            )
        if validated.events.height == 0:
            raise IngestionFailedError(
                "no_valid_events", "no record produced a valid event", report, validated.rejections
            )

        with self.engine.begin() as connection:
            self._renew(connection, job, status=JobStatus.PROCESSING)
            jobs.replace_rejections(connection, job.id, validated.rejections)
            self.writer.create_staging(
                connection,
                StagingDataset(
                    id=dataset_id,
                    name=job.dataset_name,
                    source_filename=job.source_filename,
                    source_format=validated.source_format,
                    source_sha256=job.source_sha256,
                    source_bytes=job.source_bytes,
                    ingestion_settings=report.settings,
                    parser_version=PARSER_VERSION,
                ),
            )
        rows = validated.events.iter_rows()
        loaded = 0
        while batch := list(islice(rows, COPY_BATCH)):
            with self.engine.begin() as connection:
                self._renew(connection, job, records_processed=loaded + len(batch))
                loaded += self.writer.copy_events(connection, dataset_id, batch)
        self._heartbeat(job, loaded)
        with self.engine.begin() as connection:  # publication: one transaction
            self._renew(connection, job)
            stats = self.writer.publish(connection, dataset_id)
            expected = (report.events_accepted, report.distinct_cases, report.distinct_activities)
            actual = (stats.event_count, stats.case_count, stats.activity_count)
            if actual != expected:  # the database must agree with the report, or nothing ships
                msg = f"published counts {actual} differ from the quality report {expected}"
                raise RuntimeError(msg)
            jobs.complete(
                connection,
                job.id,
                job.lease,
                dataset_id=dataset_id,
                report=report.model_dump(mode="json"),
            )
        uploads.remove(uploads.staged_path(self.settings.upload_dir, job.id))

    def _validate(self, job: ClaimedJob) -> _Validated:
        options = job.options
        path = uploads.staged_path(self.settings.upload_dir, job.id)
        if not path.exists():
            raise IngestionFailedError("source_missing", "the uploaded file is no longer available")
        if _sha256(path) != job.source_sha256:
            raise IngestionFailedError(
                "source_changed", "the staged file no longer matches the uploaded file"
            )
        try:
            detected = detect_format(open_head(path), options.csv.encoding)
            if options.format is not None and options.format != detected:
                raise IngestionFailedError(
                    "format_mismatch", f"declared {options.format}, but the content is {detected}"
                )
            if detected is SourceFormat.CSV:
                columns = set(source_fields(path, detected, options.csv))
                missing = [name for name in options.mapping.source_fields() if name not in columns]
                if missing:
                    raise IngestionFailedError(
                        "missing_mapped_field",
                        f"{len(missing)} mapped field(s) are not columns of the file",
                    )
            normalizer = Normalizer(
                options.mapping,
                timestamp_format=options.timestamp_format,
                assume_timezone=options.assume_timezone,
                max_field_length=self.settings.max_field_length,
            )
            limits = Limits(self.settings.max_records, self.settings.max_nesting_depth)
            builder = EventFrameBuilder()
            rejections: list[Rejection] = []
            total = 0
            for record in iter_records(path, detected, options.csv, limits):
                total += 1
                result = normalizer.normalize(record.sequence, record.fields, record.error)
                if isinstance(result, CanonicalEvent):
                    builder.append(result)
                else:
                    rejections.extend(result)
                if total % HEARTBEAT_RECORDS == 0:
                    self._heartbeat(job, total)
        except SourceError as error:
            raise IngestionFailedError(error.code, error.detail) from None
        if total == 0:
            raise IngestionFailedError("empty_source", "the file contains no records")
        self._heartbeat(job, total)
        return _Validated(builder.finish(), rejections, total, normalizer.warnings, detected)

    def _report(self, job: ClaimedJob, validated: _Validated) -> QualityReport:
        settings: dict[str, Any] = job.options.model_dump(mode="json")
        return build_report(
            events=validated.events,
            rejections=validated.rejections,
            records_total=validated.records_total,
            warnings=validated.warnings,
            parser_version=PARSER_VERSION,
            source=ReportSource(
                filename=job.source_filename,
                format=validated.source_format.value,
                sha256=job.source_sha256,
                bytes=job.source_bytes,
            ),
            policy=job.options.policy.value,
            settings=settings,
        )

    # --- helpers --------------------------------------------------------------------------

    def _renew(self, connection: Connection, job: ClaimedJob, **changes: Any) -> None:
        jobs.renew(connection, job.id, job.lease, self.settings.ingestion_lease_seconds, **changes)

    def _heartbeat(self, job: ClaimedJob, records: int) -> None:
        with self.engine.begin() as connection:
            self._renew(connection, job, records_processed=records)

    def _fail(self, job: ClaimedJob, failure: IngestionFailedError) -> bool:
        """Fail the job and clean up, but only while this worker still owns it.

        A worker that lost its lease must not touch the staging data or the file that the
        new owner is working with.
        """
        with self.engine.begin() as connection:
            owned = jobs.fail(
                connection,
                job.id,
                job.lease,
                code=failure.code,
                detail=failure.detail,
                report=failure.report.model_dump(mode="json") if failure.report else None,
            )
            if not owned:
                return False
            self.writer.discard_staging(connection, dataset_id_for(job.id))
            jobs.replace_rejections(connection, job.id, failure.rejections)
        uploads.remove(uploads.staged_path(self.settings.upload_dir, job.id))
        return True

    def _release(self, job: ClaimedJob) -> None:
        try:
            with self.engine.begin() as connection:
                jobs.release(connection, job.id, job.lease)
        except TRANSIENT_ERRORS:
            logger.warning("ingestion.release_failed", job_id=str(job.id))
