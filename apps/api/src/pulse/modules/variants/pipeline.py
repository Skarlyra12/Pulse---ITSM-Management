"""One variant attempt (ADR-0040): claim → read → compute → check → publish.

The shape of an analytics attempt (ADR-0030), on the same lease protocol. Every write
transaction starts with a fenced lease renewal, so a stale attempt writes nothing. A result is
published in one transaction with all its tables and the job's completion, while the dataset is
held against deletion. A limit, a missing dataset, a version this worker does not run or a broken
invariant ends the job as failed with a stable code; an incomplete result is never stored.

The three kinds of job (grouping, comparison, clustering) go through the same four steps, each
kind behind one small interface, ``Computation``. Only ``grouping`` is registered now: a job of
another kind fails with ``algorithm_version_mismatch``, as a job of a version this worker does
not run does. This is a fourth copy of the pipeline skeleton (TB-13); its removal is planned
before Phase 06, and the shape is kept for that.
"""

import io
import platform
import time
import uuid
from typing import Any, Protocol

import polars as pl
import structlog
from psycopg import sql
from sqlalchemy import Connection, Engine, select
from sqlalchemy.dialects.postgresql import insert as pg_insert

from pulse import __version__
from pulse.config import Settings
from pulse.leasing import TRANSIENT_ERRORS, LeaseLostError, Outcome, worker_owner
from pulse.modules.event_logs.service import (
    DatasetIdentity,
    lock_published_dataset,
    read_dataset_identity,
    read_trace_events,
)
from pulse.modules.variants import jobs
from pulse.modules.variants.engine import (
    ALGORITHM,
    ALGORITHM_VERSION,
    CONFIG,
    SCHEMA_VERSION,
    Grouping,
    group,
    violations,
)
from pulse.modules.variants.engine import checksum as grouping_checksum
from pulse.modules.variants.identity import grouping_id_for
from pulse.modules.variants.jobs import ClaimedVariantJob
from pulse.modules.variants.models import VariantGrouping, VariantKind

logger = structlog.get_logger("pulse.variants")


class VariantFailedError(Exception):
    def __init__(self, code: str, detail: str) -> None:
        super().__init__(detail)
        self.code = code
        self.detail = detail


class Clock:
    """Milliseconds per stage of one attempt."""

    def __init__(self) -> None:
        self.timings: dict[str, int] = {}

    def measure(self, stage: str, started: float) -> None:
        self.timings[stage] = round((time.perf_counter() - started) * 1000)


class Computation(Protocol):
    """One kind of job, in the four steps of an attempt.

    ``read`` runs in the attempt's ``REPEATABLE READ`` snapshot, which ends before ``compute``.
    ``check`` returns the violated invariants, one line each, with counts only. ``publish`` runs
    in the publishing transaction, after the lease was renewed and the dataset locked, and
    returns the ID of the stored outcome.
    """

    kind: VariantKind
    algorithm: str
    algorithm_version: str

    def read(self, reader: Connection, job: ClaimedVariantJob, settings: Settings) -> Any: ...

    def compute(self, job: ClaimedVariantJob, source: Any, clock: Clock) -> Any: ...

    def check(self, job: ClaimedVariantJob, source: Any, result: Any) -> list[str]: ...

    def checksum(self, result: Any) -> str: ...

    def publish(
        self, connection: Connection, job: ClaimedVariantJob, result: Any, checksum: str
    ) -> uuid.UUID: ...


# --- grouping ------------------------------------------------------------------------------


class GroupingSource:
    """The events of one dataset, and the counts the dataset states about itself.

    The events are handed over once. Nothing else keeps them, so that their text is released as
    soon as the grouping has numbered it.
    """

    def __init__(self, events: pl.DataFrame, identity: DatasetIdentity) -> None:
        self._events: pl.DataFrame | None = events
        self.events = identity.event_count
        self.cases = identity.case_count

    def take_events(self) -> pl.DataFrame:
        events, self._events = self._events, None
        if events is None:
            msg = "the events were handed over already"
            raise RuntimeError(msg)
        return events


class GroupingComputation:
    kind = VariantKind.GROUPING
    algorithm = ALGORITHM
    algorithm_version = ALGORITHM_VERSION

    def read(self, reader: Connection, job: ClaimedVariantJob, settings: Settings) -> Any:
        identity = read_dataset_identity(reader, job.dataset_id)
        if identity is None:
            raise VariantFailedError("dataset_not_found", "the dataset no longer exists")
        if identity.fingerprint() != job.dataset_fingerprint:
            raise VariantFailedError("dataset_changed", "the dataset is not the one requested")
        if identity.event_count > settings.variants_max_events:
            raise VariantFailedError(
                "too_many_events",
                f"{identity.event_count} events exceed the limit of {settings.variants_max_events}",
            )
        return GroupingSource(read_trace_events(reader, job.dataset_id), identity)

    def compute(self, job: ClaimedVariantJob, source: GroupingSource, clock: Clock) -> Grouping:
        started = time.perf_counter()
        grouping = group(source.take_events())
        clock.measure("computation_ms", started)
        return grouping

    def check(self, job: ClaimedVariantJob, source: GroupingSource, result: Grouping) -> list[str]:
        return violations(result, source.events, source.cases)

    def checksum(self, result: Grouping) -> str:
        return grouping_checksum(result)

    def publish(
        self, connection: Connection, job: ClaimedVariantJob, result: Grouping, checksum: str
    ) -> uuid.UUID:
        grouping_id = grouping_id_for(job.cache_key)
        totals = result.totals
        inserted = connection.scalar(
            pg_insert(VariantGrouping)
            .values(
                id=grouping_id,
                dataset_id=job.dataset_id,
                cache_key=job.cache_key,
                dataset_fingerprint=job.dataset_fingerprint,
                checksum=checksum,
                algorithm=ALGORITHM,
                algorithm_version=ALGORITHM_VERSION,
                schema_version=SCHEMA_VERSION,
                config=CONFIG,
                events=totals.events,
                steps=totals.steps,
                other_events=totals.other_events,
                cases=totals.cases,
                cases_with_steps=totals.cases_with_steps,
                cases_with_other_events=totals.cases_with_other_events,
                order_dependent_cases=totals.order_dependent_cases,
                variants=totals.variants,
                activities=totals.activities,
                library_versions=library_versions(),
            )
            .on_conflict_do_nothing(index_elements=[VariantGrouping.id])
            .returning(VariantGrouping.id)
        )
        if inserted is None:  # stored earlier: identical inputs must give identical results
            stored = connection.scalar(
                select(VariantGrouping.checksum).where(VariantGrouping.id == grouping_id)
            )
            if stored != checksum:
                msg = (
                    f"variant grouping {grouping_id} exists with checksum {stored}, "
                    f"recomputed {checksum}"
                )
                raise RuntimeError(msg)
            return grouping_id
        copy_frame(connection, "variant_activity", _with_grouping(result.activities, grouping_id))
        copy_frame(
            connection,
            "variant",
            _with_grouping(_arrays(result.variants, "steps"), grouping_id),
        )
        copy_frame(
            connection,
            "variant_case",
            _with_grouping(_arrays(result.cases, "instants"), grouping_id),
        )
        return grouping_id


COMPUTATIONS: dict[VariantKind, Computation] = {
    VariantKind.GROUPING: GroupingComputation(),
}


def library_versions() -> dict[str, str]:
    """What computed a result. Stored beside it; in neither its key nor its checksum."""
    return {"pulse": __version__, "python": platform.python_version(), "polars": pl.__version__}


# --- the attempt ---------------------------------------------------------------------------


class VariantPipeline:
    def __init__(self, engine: Engine, settings: Settings, owner: str | None = None) -> None:
        self.engine = engine
        self.settings = settings
        self.owner = owner or worker_owner()

    def run(self, job_id: uuid.UUID) -> Outcome:
        lease_seconds = self.settings.variants_lease_seconds
        with self.engine.begin() as connection:
            job = jobs.claim(connection, job_id, self.owner, lease_seconds)
        if job is None:
            with self.engine.connect() as connection:
                busy = jobs.JOBS.is_running(connection, job_id)
            logger.info("variants.busy" if busy else "variants.skipped", job_id=str(job_id))
            return Outcome.BUSY if busy else Outcome.SKIPPED
        log = logger.bind(job_id=str(job_id), kind=job.kind, attempt=job.attempts)
        log.info("variants.claimed")
        try:
            if job.attempts > self.settings.variants_max_attempts:
                raise VariantFailedError(
                    "attempts_exhausted",
                    f"the computation was attempted {job.attempts - 1} times without finishing",
                )
            self._process(job)
        except VariantFailedError as failure:
            return self._fail(job, failure.code, failure.detail, log)
        except LeaseLostError:
            log.warning("variants.lease_lost")
            return Outcome.SKIPPED
        except TRANSIENT_ERRORS:
            log.warning("variants.transient_error", exc_info=True)
            with self.engine.begin() as connection:
                jobs.JOBS.release(connection, job.id, job.lease)
            raise
        except Exception:
            log.exception("variants.unexpected_error")
            return self._fail(
                job, "internal_error", "an unexpected error occurred; quote the job ID", log
            )
        log.info("variants.completed")
        return Outcome.COMPLETED

    # --- stages ---------------------------------------------------------------------------

    def _computation(self, job: ClaimedVariantJob) -> Computation:
        computation = COMPUTATIONS.get(job.kind)
        if computation is None:
            raise VariantFailedError(
                "algorithm_version_mismatch",
                f"this worker does not run {job.kind} computations; request it again",
            )
        if job.algorithm != computation.algorithm or (
            job.algorithm_version != computation.algorithm_version
        ):
            raise VariantFailedError(
                "algorithm_version_mismatch",
                f"requested {job.algorithm} {job.algorithm_version}, this worker runs "
                f"{computation.algorithm} {computation.algorithm_version}; request it again",
            )
        return computation

    def _process(self, job: ClaimedVariantJob) -> None:
        clock = Clock()
        started_all = time.perf_counter()
        self._heartbeat(job)
        computation = self._computation(job)

        started = time.perf_counter()
        snapshot = self.engine.connect().execution_options(isolation_level="REPEATABLE READ")
        with snapshot as reader, reader.begin():
            source = computation.read(reader, job, self.settings)
        clock.measure("retrieval_ms", started)
        self._heartbeat(job)

        result = computation.compute(job, source, clock)
        started = time.perf_counter()
        problems = computation.check(job, source, result)
        clock.measure("verification_ms", started)
        if problems:
            logger.error("variants.invariant_violation", job_id=str(job.id), problems=problems[:10])
            raise VariantFailedError(
                "invariant_violation", "the computed result failed its consistency checks"
            )
        del source

        started = time.perf_counter()
        digest = computation.checksum(result)
        clock.measure("serialization_ms", started)
        self._heartbeat(job)

        started = time.perf_counter()
        with self.engine.begin() as connection:  # publication: one transaction
            self._renew(connection, job)
            if not lock_published_dataset(connection, job.dataset_id):
                raise VariantFailedError("dataset_not_found", "the dataset was deleted")
            computation.publish(connection, job, result, digest)
            clock.measure("persistence_ms", started)
            clock.measure("end_to_end_ms", started_all)
            jobs.JOBS.complete(connection, job.id, job.lease, timings=clock.timings)

    # --- helpers --------------------------------------------------------------------------

    def _renew(self, connection: Connection, job: ClaimedVariantJob, **values: Any) -> None:
        jobs.JOBS.renew(
            connection, job.id, job.lease, self.settings.variants_lease_seconds, **values
        )

    def _heartbeat(self, job: ClaimedVariantJob) -> None:
        with self.engine.begin() as connection:
            self._renew(connection, job)

    def _fail(self, job: ClaimedVariantJob, code: str, detail: str, log: Any) -> Outcome:
        with self.engine.begin() as connection:
            owned = jobs.JOBS.fail(connection, job.id, job.lease, code=code, detail=detail)
        if not owned:
            log.warning("variants.lease_lost")
            return Outcome.SKIPPED
        log.info("variants.failed", code=code)
        return Outcome.FAILED


# --- bulk writes ---------------------------------------------------------------------------


def _with_grouping(frame: pl.DataFrame, grouping_id: uuid.UUID) -> pl.DataFrame:
    return frame.select(pl.lit(str(grouping_id)).alias("grouping_id"), pl.all())


def _arrays(frame: pl.DataFrame, column: str) -> pl.DataFrame:
    """A list column as the text of a PostgreSQL array, such as ``{1,2,3}``; null stays null.

    A CSV has no nested values. ``COPY`` reads the text of an ``integer[]`` as it is written here.
    """
    joined = pl.col(column).list.eval(pl.element().cast(pl.String)).list.join(",")
    return frame.with_columns(pl.concat_str(pl.lit("{"), joined, pl.lit("}")).alias(column))


def copy_frame(connection: Connection, table: str, frame: pl.DataFrame) -> None:
    """Bulk-insert a frame with ``COPY … (FORMAT csv)``, inside the caller's transaction.

    Every text value is quoted and every null left bare, so PostgreSQL tells an empty
    string from a missing value. Booleans are written as true and false.
    """
    if frame.is_empty():
        return
    statement = sql.SQL("COPY {} ({}) FROM STDIN (FORMAT csv)").format(
        sql.Identifier(table), sql.SQL(", ").join(map(sql.Identifier, frame.columns))
    )
    buffer = io.BytesIO()
    frame.write_csv(buffer, include_header=False, null_value="", quote_style="non_numeric")
    raw = connection.connection.driver_connection
    with raw.cursor() as cursor, cursor.copy(statement) as copy:  # type: ignore[union-attr]
        copy.write(buffer.getvalue())
