"""One analytics attempt (ADR-0030): claim → read → order → analyse → check → publish.

The shape of a discovery attempt (ADR-0021), on the same lease protocol. Every write
transaction starts with a fenced lease renewal, so a stale attempt writes nothing. A
result is published in one transaction with all its tables and the job's completion,
while the dataset is held against deletion. A limit, a missing dataset or model, a
version this worker does not run, or a broken invariant ends the job as failed with a
stable code; an incomplete result is never stored.
"""

import io
import json
import time
import uuid
from typing import Any

import polars as pl
import structlog
from psycopg import sql
from sqlalchemy import Connection, Engine, select
from sqlalchemy.dialects.postgresql import insert as pg_insert

from pulse.config import Settings
from pulse.leasing import TRANSIENT_ERRORS, LeaseLostError, Outcome, worker_owner
from pulse.modules.analytics import jobs
from pulse.modules.analytics.engine import (
    ALGORITHM,
    ALGORITHM_VERSION,
    CASE_COLUMNS,
    EXECUTION_COLUMNS,
    RESULT_SCHEMA_VERSION,
    AnalyticsResult,
    ModelEdge,
    ModelInput,
    ModelMismatchError,
    ModelNode,
    Projection,
    UnsupportedModelError,
    analyse_ordered,
    order_events,
    violations,
)
from pulse.modules.analytics.identity import result_id_for
from pulse.modules.analytics.jobs import ClaimedAnalytics
from pulse.modules.analytics.models import AnalyticsResult as ResultRow
from pulse.modules.discovery.service import StoredModel, read_stored_model
from pulse.modules.event_logs.service import (
    lock_published_dataset,
    read_analysis_events,
    read_dataset_identity,
)

logger = structlog.get_logger("pulse.analytics")


class AnalyticsFailedError(Exception):
    def __init__(self, code: str, detail: str) -> None:
        super().__init__(detail)
        self.code = code
        self.detail = detail


def model_input(stored: StoredModel) -> ModelInput:
    """The engine's view of a stored model: identity, versions and elements in order."""
    graph = stored.graph
    return ModelInput(
        id=stored.id,
        checksum=stored.checksum,
        algorithm=stored.algorithm,
        algorithm_version=stored.algorithm_version,
        schema_version=stored.schema_version,
        projection=Projection(graph.config.projection.value),
        events=graph.events,
        cases=graph.cases,
        nodes=tuple(
            ModelNode(node.id, node.activity, node.lifecycle, position)
            for position, node in enumerate(graph.nodes)
        ),
        edges=tuple(
            ModelEdge(edge.id, edge.source, edge.target, position, edge.occurrences)
            for position, edge in enumerate(graph.edges)
        ),
    )


class _Stopwatch:
    def __init__(self) -> None:
        self.timings: dict[str, int] = {}

    def measure(self, stage: str, started: float) -> None:
        self.timings[stage] = round((time.perf_counter() - started) * 1000)


class AnalyticsPipeline:
    def __init__(self, engine: Engine, settings: Settings, owner: str | None = None) -> None:
        self.engine = engine
        self.settings = settings
        self.owner = owner or worker_owner()

    def run(self, job_id: uuid.UUID) -> Outcome:
        lease_seconds = self.settings.analytics_lease_seconds
        with self.engine.begin() as connection:
            job = jobs.claim(connection, job_id, self.owner, lease_seconds)
        if job is None:
            with self.engine.connect() as connection:
                busy = jobs.JOBS.is_running(connection, job_id)
            logger.info("analytics.busy" if busy else "analytics.skipped", job_id=str(job_id))
            return Outcome.BUSY if busy else Outcome.SKIPPED
        log = logger.bind(job_id=str(job_id), attempt=job.attempts)
        log.info("analytics.claimed")
        try:
            if job.attempts > self.settings.analytics_max_attempts:
                raise AnalyticsFailedError(
                    "attempts_exhausted",
                    f"analytics was attempted {job.attempts - 1} times without finishing",
                )
            self._process(job)
        except AnalyticsFailedError as failure:
            return self._fail(job, failure.code, failure.detail, log)
        except LeaseLostError:
            log.warning("analytics.lease_lost")
            return Outcome.SKIPPED
        except TRANSIENT_ERRORS:
            log.warning("analytics.transient_error", exc_info=True)
            with self.engine.begin() as connection:
                jobs.JOBS.release(connection, job.id, job.lease)
            raise
        except Exception:
            log.exception("analytics.unexpected_error")
            return self._fail(
                job, "internal_error", "an unexpected error occurred; quote the job ID", log
            )
        log.info("analytics.completed")
        return Outcome.COMPLETED

    # --- stages ---------------------------------------------------------------------------

    def _process(self, job: ClaimedAnalytics) -> None:
        clock = _Stopwatch()
        started_all = time.perf_counter()
        self._heartbeat(job)
        snapshot = self.engine.connect().execution_options(isolation_level="REPEATABLE READ")
        with snapshot as reader, reader.begin():
            identity = read_dataset_identity(reader, job.dataset_id)
            if identity is None:
                raise AnalyticsFailedError("dataset_not_found", "the dataset no longer exists")
            if job.algorithm_version != ALGORITHM_VERSION:
                raise AnalyticsFailedError(
                    "algorithm_version_mismatch",
                    f"requested {ALGORITHM} {job.algorithm_version}, this worker runs "
                    f"{ALGORITHM_VERSION}; request the analytics again",
                )
            if identity.fingerprint() != job.dataset_fingerprint:
                raise AnalyticsFailedError(
                    "dataset_changed", "the dataset is not the one requested"
                )
            stored = read_stored_model(reader, job.model_id)
            if stored is None:
                raise AnalyticsFailedError("model_not_found", "the process model no longer exists")
            if stored.checksum != job.model_checksum:
                raise AnalyticsFailedError("model_changed", "the model is not the one requested")
            model = model_input(stored)
            if not model.supported:
                raise AnalyticsFailedError(
                    "model_version_unsupported",
                    f"models from {model.algorithm} {model.algorithm_version} (schema "
                    f"{model.schema_version}) are not supported by {ALGORITHM} "
                    f"{ALGORITHM_VERSION}; discover the model again",
                )
            if identity.event_count > self.settings.analytics_max_events:
                raise AnalyticsFailedError(
                    "too_many_events",
                    f"{identity.event_count} events exceed the limit of "
                    f"{self.settings.analytics_max_events}",
                )
            started = time.perf_counter()
            events = read_analysis_events(reader, job.dataset_id)
            clock.measure("retrieval_ms", started)
        self._heartbeat(job)

        started = time.perf_counter()
        ordered = order_events(events)
        del events
        clock.measure("ordering_ms", started)

        try:
            result = analyse_ordered(ordered, model, job.config, clock.timings)
        except (ModelMismatchError, UnsupportedModelError) as mismatch:
            logger.error("analytics.model_mismatch", job_id=str(job.id), problem=str(mismatch))
            raise AnalyticsFailedError(
                "invariant_violation", "the events do not reproduce the model's transitions"
            ) from None
        del ordered
        problems = violations(result, model)
        if problems:
            logger.error(
                "analytics.invariant_violation", job_id=str(job.id), problems=problems[:10]
            )
            raise AnalyticsFailedError(
                "invariant_violation", "the computed result failed its consistency checks"
            )

        started = time.perf_counter()
        checksum = result.checksum()
        clock.measure("serialization_ms", started)
        self._heartbeat(job)

        started = time.perf_counter()
        with self.engine.begin() as connection:  # publication: one transaction
            self._renew(connection, job)
            if not lock_published_dataset(connection, job.dataset_id):
                raise AnalyticsFailedError("dataset_not_found", "the dataset was deleted")
            result_id = self._publish(connection, job, result, checksum)
            clock.measure("persistence_ms", started)
            clock.measure("end_to_end_ms", started_all)
            jobs.JOBS.complete(
                connection, job.id, job.lease, result_id=result_id, timings=clock.timings
            )

    def _publish(
        self, connection: Connection, job: ClaimedAnalytics, result: AnalyticsResult, checksum: str
    ) -> uuid.UUID:
        result_id = result_id_for(job.cache_key)
        canonical = result.canonical()
        inserted = connection.scalar(
            pg_insert(ResultRow)
            .values(
                id=result_id,
                dataset_id=job.dataset_id,
                model_id=job.model_id,
                cache_key=job.cache_key,
                dataset_fingerprint=job.dataset_fingerprint,
                model_checksum=job.model_checksum,
                algorithm=ALGORITHM,
                algorithm_version=ALGORITHM_VERSION,
                schema_version=RESULT_SCHEMA_VERSION,
                config=job.config.normalized(),
                summary=canonical["summary"],
                case_throughput=canonical["case_throughput"],
                observed_span=canonical["observed_span"],
                checksum=checksum,
            )
            .on_conflict_do_nothing(index_elements=[ResultRow.id])
            .returning(ResultRow.id)
        )
        if inserted is None:  # stored earlier: identical inputs must give identical results
            stored = connection.scalar(select(ResultRow.checksum).where(ResultRow.id == result_id))
            if stored != checksum:
                msg = (
                    f"analytics result {result_id} exists with checksum {stored}, "
                    f"recomputed {checksum}"
                )
                raise RuntimeError(msg)
            return result_id
        _copy_frame(connection, "analytics_transition", _transition_frame(result_id, result))
        _copy_frame(connection, "analytics_activity", _activity_frame(result_id, result))
        _copy_frame(connection, "analytics_case", _case_frame(result_id, result))
        _copy_frame(connection, "analytics_execution", _execution_frame(result_id, result))
        _copy_frame(connection, "analytics_rework", _rework_frame(result_id, result))
        return result_id

    # --- helpers --------------------------------------------------------------------------

    def _renew(self, connection: Connection, job: ClaimedAnalytics, **values: Any) -> None:
        jobs.JOBS.renew(
            connection, job.id, job.lease, self.settings.analytics_lease_seconds, **values
        )

    def _heartbeat(self, job: ClaimedAnalytics) -> None:
        with self.engine.begin() as connection:
            self._renew(connection, job)

    def _fail(self, job: ClaimedAnalytics, code: str, detail: str, log: Any) -> Outcome:
        with self.engine.begin() as connection:
            owned = jobs.JOBS.fail(connection, job.id, job.lease, code=code, detail=detail)
        if not owned:
            log.warning("analytics.lease_lost")
            return Outcome.SKIPPED
        log.info("analytics.failed", code=code)
        return Outcome.FAILED


# --- bulk writes ---------------------------------------------------------------------------


def _with_result(frame: pl.DataFrame, result_id: uuid.UUID) -> pl.DataFrame:
    return frame.select(pl.lit(str(result_id)).alias("result_id"), pl.all())


def _transition_frame(result_id: uuid.UUID, result: AnalyticsResult) -> pl.DataFrame:
    rows = [
        {
            "edge_id": str(metric.edge_id),
            "position": metric.position,
            "source_node_id": str(metric.source),
            "target_node_id": str(metric.target),
            "pairs": metric.elapsed.count,
            "zero": metric.elapsed.zero,
            "min_us": metric.elapsed.minimum,
            "max_us": metric.elapsed.maximum,
            "median_us": metric.elapsed.median,
            "mean_us": metric.elapsed.mean,
            "p90_us": metric.elapsed.p90,
            "p95_us": metric.elapsed.p95,
            "total_us": str(metric.elapsed.total),
            "histogram": json.dumps(list(metric.elapsed.histogram)),
        }
        for metric in result.transitions
    ]
    schema = {
        "edge_id": pl.String, "position": pl.Int64, "source_node_id": pl.String,
        "target_node_id": pl.String, "pairs": pl.Int64, "zero": pl.Int64, "min_us": pl.Int64,
        "max_us": pl.Int64, "median_us": pl.Int64, "mean_us": pl.Int64, "p90_us": pl.Int64,
        "p95_us": pl.Int64, "total_us": pl.String, "histogram": pl.String,
    }  # fmt: skip
    return _with_result(pl.DataFrame(rows, schema=schema), result_id)


def _activity_frame(result_id: uuid.UUID, result: AnalyticsResult) -> pl.DataFrame:
    rows = [
        {
            "activity": metric.activity,
            "position": position,
            "executions": metric.executions,
            "cases": metric.cases,
            "rework_cases": metric.rework_cases,
            "extra_executions": metric.extra_executions,
            "lifecycle_recorded": metric.lifecycle_recorded,
            "processing": json.dumps(metric.processing.canonical()),
            "waiting": json.dumps(metric.waiting.canonical()),
        }
        for position, metric in enumerate(result.activities)
    ]
    schema = {
        "activity": pl.String, "position": pl.Int64, "executions": pl.Int64, "cases": pl.Int64,
        "rework_cases": pl.Int64, "extra_executions": pl.Int64, "lifecycle_recorded": pl.Boolean,
        "processing": pl.String, "waiting": pl.String,
    }  # fmt: skip
    return _with_result(pl.DataFrame(rows, schema=schema), result_id)


def _case_frame(result_id: uuid.UUID, result: AnalyticsResult) -> pl.DataFrame:
    return _with_result(
        result.cases.select(CASE_COLUMNS).rename(
            {"first_ts": "first_us", "last_ts": "last_us", "span": "span_us"}
        ),
        result_id,
    )


def _execution_frame(result_id: uuid.UUID, result: AnalyticsResult) -> pl.DataFrame:
    frame = (
        result.executions.select(EXECUTION_COLUMNS)
        .rename(
            {
                "start_ts": "start_us",
                "complete_ts": "complete_us",
                "duration": "duration_us",
                "previous_ts": "previous_us",
                "waiting": "waiting_us",
            }
        )
        .with_row_index("position")
    )
    return _with_result(frame.with_columns(pl.col("position").cast(pl.Int64)), result_id)


def _rework_frame(result_id: uuid.UUID, result: AnalyticsResult) -> pl.DataFrame:
    return _with_result(result.rework.select("activity", "case_id", "executions"), result_id)


def _copy_frame(connection: Connection, table: str, frame: pl.DataFrame) -> None:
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
