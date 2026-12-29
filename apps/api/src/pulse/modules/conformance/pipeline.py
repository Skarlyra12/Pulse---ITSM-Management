"""One attempt at a check (ADR-0046): claim → read → model → forms → checks → alignments →
verify → publish.

The fifth job on the shared runner of ``pulse.leasing`` (ADR-0043). Every write transaction starts
with a fenced lease renewal, so a stale attempt writes nothing. The lease is renewed at each stage
boundary, and from inside the engine between forms and inside one check or one search. A result
is published in one transaction with all its tables and the job's completion, while the dataset and
the model are held against deletion. A limit, a missing dataset or model, a version this worker
does not compute or a broken invariant ends the job as failed with a stable code and the fixed
text of that code, which never holds a name, a case ID or any other value of a log or a model. An
incomplete result is never stored.
"""

import io
import platform
import time
import uuid
from collections.abc import Callable
from dataclasses import asdict
from typing import Any, Final

import polars as pl
import structlog
from psycopg import sql
from sqlalchemy import Connection, Engine, select
from sqlalchemy.dialects.postgresql import insert as pg_insert

from pulse import __version__
from pulse.config import Settings
from pulse.leasing import JobFailedError, LeasedPipeline, Stopwatch
from pulse.modules.conformance import jobs
from pulse.modules.conformance.engine import (
    ALGORITHM,
    ALGORITHM_VERSION,
    SCHEMA_VERSION,
    Alignments,
    Budgets,
    Checks,
    Forms,
    Model,
    Result,
    TooManyDeviationsError,
    align_forms,
    assemble,
    check_forms,
    read_canonical,
    violations,
)
from pulse.modules.conformance.engine.forms import forms
from pulse.modules.conformance.identity import budgets_of_config, cache_key_of, result_id_for
from pulse.modules.conformance.jobs import JOBS, ClaimedConformanceJob
from pulse.modules.conformance.models import ConformanceResult, ReferenceModel
from pulse.modules.event_logs.service import (
    DatasetIdentity,
    lock_published_dataset,
    read_dataset_identity,
    read_trace_events,
)

logger = structlog.get_logger("pulse.conformance")

# The text that a failed job stores, fixed for its code (ADR-0046). ``attempts_exhausted`` and
# ``internal_error`` have the texts of the shared runner.
FAILURE_TEXTS: Final = {
    "dataset_not_found": "the dataset no longer exists",
    "dataset_changed": "the dataset is not the one requested",
    "too_many_events": "the dataset has more events than the limit of a check",
    "too_many_deviations": "the result would have more deviations than the limit of a check",
    "model_not_found": "the reference model no longer exists",
    "algorithm_version_mismatch": (
        "this worker does not compute what was requested; request the check again"
    ),
    "invariant_violation": "the computed result failed its consistency checks",
    "checksum_mismatch": "a recomputed result differs from the stored one",
}

# A computation reports progress far more often than a lease needs renewing.
_RENEWAL_SECONDS = 5.0


class ConformanceFailedError(JobFailedError):
    """A check that ends as failed, with a stable code."""

    def __init__(self, code: str, detail: str | None = None) -> None:
        super().__init__(code, FAILURE_TEXTS[code] if detail is None else detail)


class ConformancePipeline(LeasedPipeline[ClaimedConformanceJob]):
    jobs = JOBS
    logger = logger
    events = "conformance"
    failure = ConformanceFailedError
    subject = "the check"

    def __init__(self, engine: Engine, settings: Settings, owner: str | None = None) -> None:
        super().__init__(
            engine,
            owner,
            lease_seconds=settings.conformance_lease_seconds,
            max_attempts=settings.conformance_max_attempts,
        )
        self.settings = settings

    def _claim(self, connection: Connection, job_id: uuid.UUID) -> ClaimedConformanceJob | None:
        return jobs.claim(connection, job_id, self.owner, self.lease_seconds)

    # --- stages ---------------------------------------------------------------------------

    def _process(self, job: ClaimedConformanceJob) -> None:
        clock = Stopwatch()
        started_all = time.perf_counter()
        self._heartbeat(job)
        if (job.algorithm, job.algorithm_version) != (ALGORITHM, ALGORITHM_VERSION):
            raise ConformanceFailedError("algorithm_version_mismatch")
        # The budgets are the requested ones: they are part of the result's identity.
        budgets = budgets_of_config(job.config)
        if cache_key_of(job.dataset_fingerprint, job.model_checksum, budgets) != job.cache_key:
            raise ConformanceFailedError("algorithm_version_mismatch")

        started = time.perf_counter()
        snapshot = self.engine.connect().execution_options(isolation_level="REPEATABLE READ")
        with snapshot as reader, reader.begin():
            identity, name, document, events = self._read(reader, job)
        clock.measure("retrieval_ms", started)
        self._heartbeat(job)

        started = time.perf_counter()
        model = read_canonical(document.encode(), name)
        clock.measure("model_ms", started)
        self._heartbeat(job)

        progress = self._throttled_heartbeat(job)
        started = time.perf_counter()
        found = forms(events, model.machine().activities)
        del events
        progress()
        clock.measure("forms_ms", started)
        self._heartbeat(job)

        started = time.perf_counter()
        checks = check_forms(found, model, budgets, progress)
        clock.measure("checks_ms", started)
        self._heartbeat(job)

        started = time.perf_counter()
        alignments = self._align(job, found, checks, model, budgets, progress)
        self._heartbeat(job)
        result = assemble(found, checks, alignments, model, budgets)
        clock.measure("alignments_ms", started)
        del found, checks, alignments
        self._heartbeat(job)

        started = time.perf_counter()
        problems = violations(result, model, events=identity.event_count, cases=identity.case_count)
        clock.measure("verification_ms", started)
        if problems:  # lines with counts only, never a name or a case ID
            logger.error(
                "conformance.invariant_violation", job_id=str(job.id), problems=problems[:10]
            )
            raise ConformanceFailedError("invariant_violation")
        self._heartbeat(job)

        started = time.perf_counter()
        checksum = result.checksum()
        clock.measure("serialization_ms", started)
        self._heartbeat(job)

        started = time.perf_counter()
        with self.engine.begin() as connection:  # publication: one transaction
            self._renew(connection, job)
            if not lock_published_dataset(connection, job.dataset_id):
                raise ConformanceFailedError("dataset_not_found")
            if not _lock_model(connection, job):
                raise ConformanceFailedError("model_not_found")
            _publish(connection, job, result, checksum)
            clock.measure("persistence_ms", started)
            clock.measure("end_to_end_ms", started_all)
            jobs.JOBS.complete(connection, job.id, job.lease, timings=clock.timings)

    def _read(
        self, reader: Connection, job: ClaimedConformanceJob
    ) -> tuple[DatasetIdentity, str, str, pl.DataFrame]:
        """The dataset's identity, the model's name and document and the events, from the
        snapshot of the caller's transaction."""
        identity = read_dataset_identity(reader, job.dataset_id)
        if identity is None:
            raise ConformanceFailedError("dataset_not_found")
        if identity.fingerprint() != job.dataset_fingerprint:
            raise ConformanceFailedError("dataset_changed")
        if identity.event_count > self.settings.conformance_max_events:
            raise ConformanceFailedError("too_many_events")
        model = reader.execute(
            select(ReferenceModel.name, ReferenceModel.document, ReferenceModel.checksum).where(
                ReferenceModel.id == job.model_id
            )
        ).one_or_none()
        if model is None or model.checksum != job.model_checksum:
            raise ConformanceFailedError("model_not_found")
        return identity, model.name, model.document, read_trace_events(reader, job.dataset_id)

    def _align(
        self,
        job: ClaimedConformanceJob,
        found: Forms,
        checks: Checks,
        model: Model,
        budgets: Budgets,
        progress: Callable[[], None],
    ) -> Alignments:
        """The alignments, or the end of the job when the result would have more deviation rows
        than the limit. The same input passes it again, so it is a failure and no retry."""
        try:
            return align_forms(
                found,
                checks,
                model,
                budgets,
                progress,
                max_deviation_rows=self.settings.conformance_max_deviation_rows,
            )
        except TooManyDeviationsError as refused:
            # Counts only. The rows are those counted when the work ended, not the total.
            logger.warning(
                "conformance.too_many_deviations",
                job_id=str(job.id),
                rows=refused.rows,
                limit=refused.limit,
            )
            raise ConformanceFailedError("too_many_deviations") from None

    # --- the lease ------------------------------------------------------------------------

    def _heartbeat(self, job: ClaimedConformanceJob) -> None:
        self._beat(job)

    def _throttled_heartbeat(self, job: ClaimedConformanceJob) -> Callable[[], None]:
        """Renews the lease when some time has passed since the last renewal: every few seconds,
        and well before a short lease runs out. A lost lease ends the computation."""
        interval = min(_RENEWAL_SECONDS, self.lease_seconds / 4)
        renewed = time.monotonic()

        def progress() -> None:
            nonlocal renewed
            if time.monotonic() - renewed >= interval:
                self._heartbeat(job)
                renewed = time.monotonic()

        return progress


# --- publication ------------------------------------------------------------------------------


def _lock_model(connection: Connection, job: ClaimedConformanceJob) -> bool:
    """Hold the model until the transaction ends, ``FOR KEY SHARE``; False when it is gone."""
    checksum = connection.scalar(
        select(ReferenceModel.checksum)
        .where(ReferenceModel.id == job.model_id)
        .with_for_update(read=True, key_share=True)
    )
    return checksum == job.model_checksum


def _publish(
    connection: Connection, job: ClaimedConformanceJob, result: Result, checksum: str
) -> None:
    """The result and its tables, in the caller's transaction. A result that is stored already
    must be the one just computed: nothing is overwritten."""
    result_id = result_id_for(job.cache_key)
    inserted = connection.scalar(
        pg_insert(ConformanceResult)
        .values(
            id=result_id,
            dataset_id=job.dataset_id,
            model_id=job.model_id,
            cache_key=job.cache_key,
            dataset_fingerprint=job.dataset_fingerprint,
            model_checksum=result.model_checksum,
            checksum=checksum,
            algorithm=ALGORITHM,
            algorithm_version=ALGORITHM_VERSION,
            schema_version=SCHEMA_VERSION,
            config=result.budgets.config(),
            library_versions=library_versions(),
            **asdict(result.totals),
        )
        .on_conflict_do_nothing(index_elements=[ConformanceResult.id])
        .returning(ConformanceResult.id)
    )
    if inserted is None:  # stored earlier: identical inputs must give identical results
        stored = connection.scalar(
            select(ConformanceResult.checksum).where(ConformanceResult.id == result_id)
        )
        if stored != checksum:
            raise ConformanceFailedError("checksum_mismatch")
        return
    # In the order in which the foreign keys allow the rows to be written.
    for table, frame in (
        ("conformance_activity", result.activities),
        ("conformance_form", result.forms),
        ("conformance_case", result.cases),
        ("conformance_deviation", result.deviations),
    ):
        _copy_frame(connection, table, _as_rows(frame, result_id))


def library_versions() -> dict[str, str]:
    """What computed a result. Stored beside it; in neither its key nor its checksum."""
    return {"pulse": __version__, "python": platform.python_version(), "polars": pl.__version__}


def _as_rows(frame: pl.DataFrame, result_id: uuid.UUID) -> pl.DataFrame:
    """The rows of one result as ``COPY`` reads them: the result's ID first, and a list column as
    the text of a PostgreSQL array such as ``{1,2,3}``. A null list stays null."""
    # By type, not by name: an activity's ``steps`` is a count, a form's ``steps`` is a list.
    arrays = [name for name, dtype in frame.schema.items() if isinstance(dtype, pl.List)]
    return frame.with_columns(
        pl.concat_str(
            pl.lit("{"),
            pl.col(name).list.eval(pl.element().cast(pl.String)).list.join(","),
            pl.lit("}"),
        ).alias(name)
        for name in arrays
    ).select(pl.lit(str(result_id)).alias("result_id"), pl.all())


def _copy_frame(connection: Connection, table: str, frame: pl.DataFrame) -> None:
    """Bulk-insert a frame with ``COPY … (FORMAT csv)``, inside the caller's transaction.

    Every text value is quoted and every null left bare, so PostgreSQL tells an empty string
    from a missing value. Booleans are written as true and false.
    """
    if frame.is_empty():
        return
    statement = sql.SQL("COPY {} ({}) FROM STDIN (FORMAT csv)").format(
        sql.Identifier(table), sql.SQL(", ").join(map(sql.Identifier, frame.columns))
    )
    buffer = io.BytesIO()
    frame.write_csv(buffer, include_header=False, null_value="", quote_style="non_numeric")
    raw: Any = connection.connection.driver_connection
    with raw.cursor() as cursor, cursor.copy(statement) as copy:
        copy.write(buffer.getvalue())
