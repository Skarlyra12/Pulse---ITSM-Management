"""One variant attempt (ADR-0040): claim → read → compute → check → publish.

The shape of an analytics attempt (ADR-0030), on the same lease protocol. Every write
transaction starts with a fenced lease renewal, so a stale attempt writes nothing. A result is
published in one transaction with all its tables and the job's completion, while the dataset is
held against deletion. A limit, a missing dataset, a version this worker does not run or a broken
invariant ends the job as failed with a stable code; an incomplete result is never stored.

The three kinds of job (grouping, comparison, clustering) go through the same four steps, each
kind behind one small interface, ``Computation``. All three are registered: a job of a kind
without one fails with ``algorithm_version_mismatch``, as a job of a version this worker does not
run does. A comparison and a clustering read only the stored grouping, never events. A
computation calls ``progress`` as it goes, so that the lease of a long one is renewed. This is a
fourth copy of the pipeline skeleton (TB-13); its removal is planned before Phase 06, and the
shape is kept for that.
"""

import io
import platform
import time
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Protocol

import polars as pl
import structlog
from psycopg import sql
from sqlalchemy import Connection, Engine, Select, select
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
from pulse.modules.variants import filters, jobs
from pulse.modules.variants.engine import (
    ALGORITHM,
    ALGORITHM_VERSION,
    CONFIG,
    SCHEMA_VERSION,
    Grouping,
    comparison,
    group,
    violations,
)
from pulse.modules.variants.engine import checksum as grouping_checksum
from pulse.modules.variants.engine import clustering as clustering_engine
from pulse.modules.variants.engine.filters import CaseFilter
from pulse.modules.variants.identity import (
    CLUSTERING_GROUPING_VERSIONS,
    clustering_cache_key,
    clustering_id_for,
    comparison_cache_key,
    comparison_id_for,
    grouping_id_for,
)
from pulse.modules.variants.jobs import ClaimedVariantJob
from pulse.modules.variants.models import (
    Variant,
    VariantCase,
    VariantClustering,
    VariantComparison,
    VariantGrouping,
    VariantKind,
)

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

    def compute(
        self, job: ClaimedVariantJob, source: Any, clock: Clock, progress: Callable[[], None]
    ) -> Any: ...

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

    def compute(
        self,
        job: ClaimedVariantJob,
        source: GroupingSource,
        clock: Clock,
        progress: Callable[[], None],
    ) -> Grouping:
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
        copy_frame(
            connection,
            "variant_activity",
            _with_key(result.activities, "grouping_id", grouping_id),
        )
        copy_frame(
            connection,
            "variant",
            _with_key(_arrays(result.variants, "steps"), "grouping_id", grouping_id),
        )
        copy_frame(
            connection,
            "variant_case",
            _with_key(_arrays(result.cases, "instants"), "grouping_id", grouping_id),
        )
        return grouping_id


# --- comparison ----------------------------------------------------------------------------

_FETCH = 50_000  # rows held as Python objects at a time


@dataclass(frozen=True, eq=False)
class ComparisonSource:
    """The stored rows of one grouping, with the outcome of both filters for every case."""

    variants: pl.DataFrame  # comparison.VARIANT_COLUMNS
    cases: pl.DataFrame  # comparison.CASE_COLUMNS
    case_count: int
    filter_a: CaseFilter
    filter_b: CaseFilter
    max_steps: int
    grouping_checksum: str


@dataclass(frozen=True, eq=False)
class ComparisonResult:
    compared: comparison.Comparison
    filter_a: CaseFilter
    filter_b: CaseFilter
    grouping_checksum: str


class ComparisonComputation:
    kind = VariantKind.COMPARISON
    algorithm = comparison.ALGORITHM
    algorithm_version = comparison.ALGORITHM_VERSION

    def read(
        self, reader: Connection, job: ClaimedVariantJob, settings: Settings
    ) -> ComparisonSource:
        grouping = reader.execute(
            select(
                VariantGrouping.id,
                VariantGrouping.dataset_id,
                VariantGrouping.dataset_fingerprint,
                VariantGrouping.checksum,
                VariantGrouping.algorithm,
                VariantGrouping.algorithm_version,
                VariantGrouping.cases,
            ).where(VariantGrouping.id == job.grouping_id)
        ).one_or_none()
        if grouping is None:
            raise VariantFailedError("grouping_not_found", "the grouping no longer exists")
        if grouping.algorithm != ALGORITHM or (
            grouping.algorithm_version not in comparison.GROUPING_VERSIONS
        ):
            raise VariantFailedError(
                "algorithm_version_mismatch",
                "this worker does not read a grouping of that version; request it again",
            )
        # The limit is the requested one: it is part of the result's identity, not a setting
        # of this worker.
        max_steps = job.config["max_steps"]
        filter_a = CaseFilter.from_canonical(job.config["a"])
        filter_b = CaseFilter.from_canonical(job.config["b"])
        key = comparison_cache_key(grouping.id, grouping.checksum, filter_a, filter_b, max_steps)
        numbers = {
            row.activity: row.number
            for row in reader.execute(filters.activity_query(grouping.id, filter_a, filter_b))
        }
        if (
            key != job.cache_key
            or grouping.dataset_id != job.dataset_id
            or grouping.dataset_fingerprint != job.dataset_fingerprint
            or filters.unknown_names(numbers, filter_a, filter_b)
        ):
            raise VariantFailedError("grouping_changed", "the grouping is not the one requested")
        variants = _read_frame(
            reader,
            select(Variant.number, Variant.position, Variant.steps).where(
                Variant.grouping_id == grouping.id
            ),
            {"number": pl.Int32(), "position": pl.Int32(), "steps": pl.List(pl.Int32())},
        )
        outcomes = [
            filters.outcome_expression(filters.resolve(found, numbers)).label(side)
            for side, found in (("a", filter_a), ("b", filter_b))
        ]
        cases = _read_frame(
            reader,
            filters.with_variant(
                select(VariantCase.variant_number, VariantCase.instants, *outcomes)
            ).where(VariantCase.grouping_id == grouping.id),
            {
                "variant_number": pl.Int32(),
                "instants": pl.List(pl.Int32()),
                "a": pl.String(),
                "b": pl.String(),
            },
        )
        return ComparisonSource(
            variants, cases, grouping.cases, filter_a, filter_b, max_steps, grouping.checksum
        )

    def compute(
        self,
        job: ClaimedVariantJob,
        source: ComparisonSource,
        clock: Clock,
        progress: Callable[[], None],
    ) -> ComparisonResult:
        started = time.perf_counter()
        compared = comparison.compare(source.variants, source.cases, source.max_steps)
        clock.measure("computation_ms", started)
        return ComparisonResult(
            compared, source.filter_a, source.filter_b, source.grouping_checksum
        )

    def check(
        self, job: ClaimedVariantJob, source: ComparisonSource, result: ComparisonResult
    ) -> list[str]:
        return comparison.violations(
            result.compared, source.variants, source.cases, source.case_count
        )

    def checksum(self, result: ComparisonResult) -> str:
        return comparison.checksum(
            result.compared, result.filter_a, result.filter_b, result.grouping_checksum
        )

    def publish(
        self,
        connection: Connection,
        job: ClaimedVariantJob,
        result: ComparisonResult,
        checksum: str,
    ) -> uuid.UUID:
        comparison_id = comparison_id_for(job.cache_key)
        compared = result.compared
        inserted = connection.scalar(
            pg_insert(VariantComparison)
            .values(
                id=comparison_id,
                grouping_id=job.grouping_id,
                cache_key=job.cache_key,
                checksum=checksum,
                algorithm=comparison.ALGORITHM,
                algorithm_version=comparison.ALGORITHM_VERSION,
                schema_version=comparison.SCHEMA_VERSION,
                filter_a=result.filter_a.canonical(),
                filter_b=result.filter_b.canonical(),
                max_steps=compared.max_steps,
                compared_steps=compared.compared_steps,
                limit_reached=compared.limit_reached,
                totals=compared.totals.canonical(),
                library_versions=library_versions(),
            )
            .on_conflict_do_nothing(index_elements=[VariantComparison.id])
            .returning(VariantComparison.id)
        )
        if inserted is None:  # stored earlier: identical inputs must give identical results
            stored = connection.scalar(
                select(VariantComparison.checksum).where(VariantComparison.id == comparison_id)
            )
            if stored != checksum:
                msg = (
                    f"variant comparison {comparison_id} exists with checksum {stored}, "
                    f"recomputed {checksum}"
                )
                raise RuntimeError(msg)
            return comparison_id
        copy_frame(
            connection,
            "variant_comparison_item",
            _with_key(compared.items, "comparison_id", comparison_id),
        )
        return comparison_id


# --- clustering ----------------------------------------------------------------------------


@dataclass(frozen=True, eq=False)
class ClusteringSource:
    """Every variant of one grouping, and the budgets that were requested."""

    variants: pl.DataFrame  # clustering_engine.INPUT_COLUMNS
    max_variants: int
    max_steps: int
    grouping_checksum: str


@dataclass(frozen=True, eq=False)
class ClusteringResult:
    clustered: clustering_engine.Clustering
    grouping_checksum: str


class ClusteringComputation:
    kind = VariantKind.CLUSTERING
    algorithm = clustering_engine.ALGORITHM
    algorithm_version = clustering_engine.ALGORITHM_VERSION

    def read(
        self, reader: Connection, job: ClaimedVariantJob, settings: Settings
    ) -> ClusteringSource:
        grouping = reader.execute(
            select(
                VariantGrouping.id,
                VariantGrouping.dataset_id,
                VariantGrouping.dataset_fingerprint,
                VariantGrouping.checksum,
                VariantGrouping.algorithm,
                VariantGrouping.algorithm_version,
            ).where(VariantGrouping.id == job.grouping_id)
        ).one_or_none()
        if grouping is None:
            raise VariantFailedError("grouping_not_found", "the grouping no longer exists")
        if grouping.algorithm != ALGORITHM or (
            grouping.algorithm_version not in CLUSTERING_GROUPING_VERSIONS
        ):
            raise VariantFailedError(
                "algorithm_version_mismatch",
                "this worker does not read a grouping of that version; request it again",
            )
        # The budgets are the requested ones: they are part of the result's identity, not
        # settings of this worker.
        max_variants, max_steps = job.config["max_variants"], job.config["max_steps"]
        key = clustering_cache_key(grouping.id, grouping.checksum, max_variants, max_steps)
        if (
            key != job.cache_key
            or grouping.dataset_id != job.dataset_id
            or grouping.dataset_fingerprint != job.dataset_fingerprint
        ):
            raise VariantFailedError("grouping_changed", "the grouping is not the one requested")
        variants = _read_frame(
            reader,
            select(Variant.number, Variant.position, Variant.cases, Variant.steps).where(
                Variant.grouping_id == grouping.id
            ),
            {
                "number": pl.Int32(),
                "position": pl.Int32(),
                "cases": pl.Int32(),
                "steps": pl.List(pl.Int32()),
            },
        )
        return ClusteringSource(variants, max_variants, max_steps, grouping.checksum)

    def compute(
        self,
        job: ClaimedVariantJob,
        source: ClusteringSource,
        clock: Clock,
        progress: Callable[[], None],
    ) -> ClusteringResult:
        started = time.perf_counter()
        clustered = clustering_engine.cluster(
            source.variants, source.max_variants, source.max_steps, progress
        )
        clock.measure("computation_ms", started)
        return ClusteringResult(clustered, source.grouping_checksum)

    def check(
        self, job: ClaimedVariantJob, source: ClusteringSource, result: ClusteringResult
    ) -> list[str]:
        return clustering_engine.violations(result.clustered, source.variants)

    def checksum(self, result: ClusteringResult) -> str:
        return clustering_engine.checksum(result.clustered, result.grouping_checksum)

    def publish(
        self,
        connection: Connection,
        job: ClaimedVariantJob,
        result: ClusteringResult,
        checksum: str,
    ) -> uuid.UUID:
        clustering_id = clustering_id_for(job.cache_key)
        clustered = result.clustered
        inserted = connection.scalar(
            pg_insert(VariantClustering)
            .values(
                id=clustering_id,
                grouping_id=job.grouping_id,
                cache_key=job.cache_key,
                checksum=checksum,
                algorithm=clustering_engine.ALGORITHM,
                algorithm_version=clustering_engine.ALGORITHM_VERSION,
                schema_version=clustering_engine.SCHEMA_VERSION,
                max_variants=clustered.max_variants,
                max_steps=clustered.max_steps,
                min_cases=clustered.min_cases,
                unavailable=clustered.unavailable,
                scope=clustering_engine.scope_json(clustered),
                library_versions=library_versions(),
            )
            .on_conflict_do_nothing(index_elements=[VariantClustering.id])
            .returning(VariantClustering.id)
        )
        if inserted is None:  # stored earlier: identical inputs must give identical results
            stored = connection.scalar(
                select(VariantClustering.checksum).where(VariantClustering.id == clustering_id)
            )
            if stored != checksum:
                msg = (
                    f"variant clustering {clustering_id} exists with checksum {stored}, "
                    f"recomputed {checksum}"
                )
                raise RuntimeError(msg)
            return clustering_id
        copy_frame(
            connection,
            "variant_cluster_member",
            _with_key(clustered.members, "clustering_id", clustering_id),
        )
        return clustering_id


def _read_frame(
    reader: Connection, query: Select[*tuple[Any, ...]], schema: dict[str, pl.DataType]
) -> pl.DataFrame:
    """The rows of a query as a frame, fetched in parts from a server-side cursor."""
    result = reader.execute(query.execution_options(yield_per=_FETCH))
    parts = [
        pl.DataFrame([tuple(row) for row in partition], schema=schema, orient="row")
        for partition in result.partitions()
    ]
    return pl.concat(parts) if parts else pl.DataFrame(schema=schema)


COMPUTATIONS: dict[VariantKind, Computation] = {
    VariantKind.GROUPING: GroupingComputation(),
    VariantKind.COMPARISON: ComparisonComputation(),
    VariantKind.CLUSTERING: ClusteringComputation(),
}

# A computation reports progress far more often than a lease needs renewing.
_RENEWAL_SECONDS = 5.0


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

        result = computation.compute(job, source, clock, self._throttled_heartbeat(job))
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

    def _throttled_heartbeat(self, job: ClaimedVariantJob) -> Callable[[], None]:
        """Renews the lease when some time has passed since the last renewal: every few seconds,
        and well before a short lease runs out. A lost lease ends the computation."""
        interval = min(_RENEWAL_SECONDS, self.settings.variants_lease_seconds / 4)
        renewed = time.monotonic()

        def progress() -> None:
            nonlocal renewed
            if time.monotonic() - renewed >= interval:
                self._heartbeat(job)
                renewed = time.monotonic()

        return progress

    def _fail(self, job: ClaimedVariantJob, code: str, detail: str, log: Any) -> Outcome:
        with self.engine.begin() as connection:
            owned = jobs.JOBS.fail(connection, job.id, job.lease, code=code, detail=detail)
        if not owned:
            log.warning("variants.lease_lost")
            return Outcome.SKIPPED
        log.info("variants.failed", code=code)
        return Outcome.FAILED


# --- bulk writes ---------------------------------------------------------------------------


def _with_key(frame: pl.DataFrame, column: str, result_id: uuid.UUID) -> pl.DataFrame:
    """The rows of one result, each with the result's ID first."""
    return frame.select(pl.lit(str(result_id)).alias(column), pl.all())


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
