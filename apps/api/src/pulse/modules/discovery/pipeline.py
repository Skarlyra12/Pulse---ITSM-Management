"""One discovery attempt (ADR-0021): claim → read → order → discover → check → publish.

Every write transaction starts with a fenced lease renewal, so a stale attempt writes
nothing. A model is published in one transaction with its activities, its transitions and
the job's completion, while the dataset is held against deletion. A limit, a missing
dataset or a broken invariant ends the job as failed with a stable code; an incomplete
model is never stored.
"""

import os
import socket
import time
import uuid
from collections.abc import Iterable
from enum import StrEnum
from typing import Any

import structlog
from psycopg import sql
from sqlalchemy import Connection, Engine, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.exc import InterfaceError, OperationalError

from pulse.config import Settings
from pulse.leasing import LeaseLostError
from pulse.modules.discovery import jobs
from pulse.modules.discovery.engine import (
    ALGORITHM,
    ALGORITHM_VERSION,
    MODEL_SCHEMA_VERSION,
    GraphLimitExceededError,
    Limits,
    ProcessGraph,
    discover_ordered,
    order_events,
    violations,
)
from pulse.modules.discovery.identity import model_id_for
from pulse.modules.discovery.jobs import ClaimedDiscovery
from pulse.modules.discovery.models import ProcessModel
from pulse.modules.event_logs.service import (
    lock_published_dataset,
    read_dataset_identity,
    read_trace_events,
)

logger = structlog.get_logger("pulse.discovery")

TRANSIENT_ERRORS = (OperationalError, InterfaceError)


class Outcome(StrEnum):
    COMPLETED = "completed"
    FAILED = "failed"
    SKIPPED = "skipped"  # finished already, or another attempt took over
    BUSY = "busy"  # another attempt holds a live lease


class DiscoveryFailedError(Exception):
    def __init__(self, code: str, detail: str) -> None:
        super().__init__(detail)
        self.code = code
        self.detail = detail


class _Stopwatch:
    def __init__(self) -> None:
        self.timings: dict[str, int] = {}

    def measure(self, stage: str, started: float) -> None:
        self.timings[stage] = round((time.perf_counter() - started) * 1000)


class DiscoveryPipeline:
    def __init__(self, engine: Engine, settings: Settings, owner: str | None = None) -> None:
        self.engine = engine
        self.settings = settings
        self.owner = owner or f"{socket.gethostname()}:{os.getpid()}:{uuid.uuid4().hex[:8]}"

    def run(self, job_id: uuid.UUID) -> Outcome:
        lease_seconds = self.settings.discovery_lease_seconds
        with self.engine.begin() as connection:
            job = jobs.claim(connection, job_id, self.owner, lease_seconds)
        if job is None:
            with self.engine.connect() as connection:
                busy = jobs.JOBS.is_running(connection, job_id)
            logger.info("discovery.busy" if busy else "discovery.skipped", job_id=str(job_id))
            return Outcome.BUSY if busy else Outcome.SKIPPED
        log = logger.bind(job_id=str(job_id), attempt=job.attempts)
        log.info("discovery.claimed")
        try:
            if job.attempts > self.settings.discovery_max_attempts:
                raise DiscoveryFailedError(
                    "attempts_exhausted",
                    f"discovery was attempted {job.attempts - 1} times without finishing",
                )
            self._process(job)
        except DiscoveryFailedError as failure:
            return self._fail(job, failure.code, failure.detail, log)
        except LeaseLostError:
            log.warning("discovery.lease_lost")
            return Outcome.SKIPPED
        except TRANSIENT_ERRORS:
            log.warning("discovery.transient_error", exc_info=True)
            with self.engine.begin() as connection:
                jobs.JOBS.release(connection, job.id, job.lease)
            raise
        except Exception:
            log.exception("discovery.unexpected_error")
            return self._fail(
                job, "internal_error", "an unexpected error occurred; quote the job ID", log
            )
        log.info("discovery.completed")
        return Outcome.COMPLETED

    # --- stages ---------------------------------------------------------------------------

    def _process(self, job: ClaimedDiscovery) -> None:
        clock = _Stopwatch()
        self._heartbeat(job)
        # The dataset's identity and its events come from one snapshot, so the counts
        # checked below describe exactly the events that were read.
        snapshot = self.engine.connect().execution_options(isolation_level="REPEATABLE READ")
        with snapshot as reader, reader.begin():
            identity = read_dataset_identity(reader, job.dataset_id)
            if identity is None:
                raise DiscoveryFailedError("dataset_not_found", "the dataset no longer exists")
            if job.algorithm_version != ALGORITHM_VERSION:
                raise DiscoveryFailedError(
                    "algorithm_version_mismatch",
                    f"requested {ALGORITHM} {job.algorithm_version}, this worker runs "
                    f"{ALGORITHM_VERSION}; request the model again",
                )
            if identity.fingerprint() != job.dataset_fingerprint:
                raise DiscoveryFailedError(
                    "dataset_changed", "the dataset is not the one requested"
                )
            if identity.event_count > self.settings.discovery_max_events:
                raise DiscoveryFailedError(
                    "too_many_events",
                    f"{identity.event_count} events exceed the limit of "
                    f"{self.settings.discovery_max_events}",
                )
            started = time.perf_counter()
            events = read_trace_events(reader, job.dataset_id)
            clock.measure("retrieval_ms", started)
        self._heartbeat(job)

        started = time.perf_counter()
        ordered = order_events(events)
        del events
        clock.measure("ordering_ms", started)

        started = time.perf_counter()
        limits = Limits(
            self.settings.discovery_max_activities, self.settings.discovery_max_transitions
        )
        try:
            graph = discover_ordered(ordered, job.config, limits)
        except GraphLimitExceededError as exceeded:
            raise DiscoveryFailedError(f"too_many_{exceeded.kind}", str(exceeded)) from None
        del ordered
        clock.measure("algorithm_ms", started)

        problems = violations(graph)
        if problems or graph.events != identity.event_count:
            log_problems = problems or [
                f"{graph.events} events read, {identity.event_count} expected"
            ]
            logger.error(
                "discovery.invariant_violation", job_id=str(job.id), problems=log_problems[:10]
            )
            raise DiscoveryFailedError(
                "invariant_violation", "the computed model failed its consistency checks"
            )

        started = time.perf_counter()
        checksum = graph.checksum()  # canonical serialization
        clock.measure("serialization_ms", started)
        self._heartbeat(job)

        started = time.perf_counter()
        with self.engine.begin() as connection:  # publication: one transaction
            self._renew(connection, job)
            if not lock_published_dataset(connection, job.dataset_id):
                raise DiscoveryFailedError("dataset_not_found", "the dataset was deleted")
            model_id = self._publish(connection, job, graph, checksum)
            clock.measure("persistence_ms", started)
            jobs.JOBS.complete(
                connection, job.id, job.lease, model_id=model_id, timings=clock.timings
            )

    def _publish(
        self, connection: Connection, job: ClaimedDiscovery, graph: ProcessGraph, checksum: str
    ) -> uuid.UUID:
        model_id = model_id_for(job.cache_key)
        inserted = connection.scalar(
            pg_insert(ProcessModel)
            .values(
                id=model_id,
                dataset_id=job.dataset_id,
                cache_key=job.cache_key,
                dataset_fingerprint=job.dataset_fingerprint,
                algorithm=ALGORITHM,
                algorithm_version=ALGORITHM_VERSION,
                schema_version=MODEL_SCHEMA_VERSION,
                config=job.config.normalized(),
                events=graph.events,
                cases=graph.cases,
                activities=len(graph.nodes),
                transitions=len(graph.edges),
                checksum=checksum,
            )
            .on_conflict_do_nothing(index_elements=[ProcessModel.id])
            .returning(ProcessModel.id)
        )
        if inserted is None:  # stored earlier: identical inputs must give identical results
            stored = connection.scalar(
                select(ProcessModel.checksum).where(ProcessModel.id == model_id)
            )
            if stored != checksum:
                msg = f"model {model_id} exists with checksum {stored}, recomputed {checksum}"
                raise RuntimeError(msg)
            return model_id
        node_ranks = _ranks([node.occurrences for node in graph.nodes])
        _copy(
            connection,
            "process_model_activity",
            (
                "model_id",
                "node_id",
                "position",
                "rank",
                "activity",
                "lifecycle",
                "occurrences",
                "cases",
                "starts",
                "ends",
            ),
            (
                (
                    model_id,
                    node.id,
                    position,
                    node_ranks[position],
                    node.activity,
                    node.lifecycle,
                    node.occurrences,
                    node.cases,
                    node.starts,
                    node.ends,
                )
                for position, node in enumerate(graph.nodes)
            ),
        )
        edge_ranks = _ranks([edge.occurrences for edge in graph.edges])
        _copy(
            connection,
            "process_model_transition",
            (
                "model_id",
                "edge_id",
                "position",
                "rank",
                "source_node_id",
                "target_node_id",
                "occurrences",
                "cases",
            ),
            (
                (
                    model_id,
                    edge.id,
                    position,
                    edge_ranks[position],
                    edge.source,
                    edge.target,
                    edge.occurrences,
                    edge.cases,
                )
                for position, edge in enumerate(graph.edges)
            ),
        )
        return model_id

    # --- helpers --------------------------------------------------------------------------

    def _renew(self, connection: Connection, job: ClaimedDiscovery, **values: Any) -> None:
        jobs.JOBS.renew(
            connection, job.id, job.lease, self.settings.discovery_lease_seconds, **values
        )

    def _heartbeat(self, job: ClaimedDiscovery) -> None:
        with self.engine.begin() as connection:
            self._renew(connection, job)

    def _fail(self, job: ClaimedDiscovery, code: str, detail: str, log: Any) -> Outcome:
        with self.engine.begin() as connection:
            owned = jobs.JOBS.fail(connection, job.id, job.lease, code=code, detail=detail)
        if not owned:
            log.warning("discovery.lease_lost")
            return Outcome.SKIPPED
        log.info("discovery.failed", code=code)
        return Outcome.FAILED


def _copy(
    connection: Connection, table: str, columns: tuple[str, ...], rows: Iterable[tuple[Any, ...]]
) -> None:
    """Bulk-insert with COPY, inside the caller's transaction (as ingestion loads events)."""
    statement = sql.SQL("COPY {} ({}) FROM STDIN").format(
        sql.Identifier(table), sql.SQL(", ").join(map(sql.Identifier, columns))
    )
    raw = connection.connection.driver_connection
    with raw.cursor() as cursor, cursor.copy(statement) as copy:  # type: ignore[union-attr]
        for row in rows:
            copy.write_row(row)


def _ranks(occurrences: list[int]) -> list[int]:
    """1-based rank of each position: most frequent first, ties in canonical order."""
    order = sorted(range(len(occurrences)), key=lambda index: (-occurrences[index], index))
    ranks = [0] * len(occurrences)
    for rank, index in enumerate(order, start=1):
        ranks[index] = rank
    return ranks
