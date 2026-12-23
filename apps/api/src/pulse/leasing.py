"""Leased background jobs: claims, fencing and recovery for any job table.

Every job pipeline runs its jobs the same way (ADR-0015, ADR-0021); this module holds the
shared mechanics, so no domain module depends on another. A job table needs the columns
``id``, ``status``, ``attempts``, ``lease_owner``, ``lease_expires_at``, ``enqueued_at``,
``created_at``, ``updated_at``, ``started_at``, ``finished_at``, ``error_code`` and
``error_detail``.

* **Claim.** One conditional ``UPDATE … RETURNING``: a job is claimable when pending, or
  running with an expired lease. Exactly one concurrent claimant wins, and every claim
  increments ``attempts``.
* **Fencing.** ``Lease(owner, attempt)`` is the token. Every write by a worker is
  conditional on it, so a stale worker, even one reusing an owner name, cannot write
  once a newer attempt has claimed the job.
* **Recovery.** ``requeue_stale`` hands over jobs whose message was lost or whose worker
  died, recording each hand-over before sending it. Delivery is at least once; claims
  make processing idempotent.
* **Runner.** ``LeasedPipeline`` is one attempt at a job, the part that every pipeline
  built on it shares (ADR-0043): the claim, the attempt limit, the handling of classified,
  transient and unexpected errors, the renewal and the fenced failure. A module adds how
  its job is claimed and what the job does.

``LeasedJobs`` leaves transactions to its caller; ``LeasedPipeline`` opens its own.
Synchronous, for workers.
"""

import os
import socket
import time
import uuid
from collections.abc import Callable, Iterator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import StrEnum
from typing import Any, ClassVar, Final, Literal, Protocol, TypedDict

import structlog
from celery import Celery
from sqlalchemy import (
    ColumnElement,
    Connection,
    DateTime,
    Engine,
    Row,
    Table,
    and_,
    func,
    literal,
    or_,
    select,
    update,
)
from sqlalchemy.exc import InterfaceError, OperationalError

logger = structlog.get_logger("pulse.leasing")

REQUEUE_BATCH = 100

# Infrastructure errors worth retrying (the database went away); never input errors.
TRANSIENT_ERRORS = (OperationalError, InterfaceError)

# A computation reports progress far more often than a lease needs renewing.
_RENEWAL_SECONDS = 5.0


class _LeasedTaskOptions(TypedDict):
    bind: Literal[True]
    autoretry_for: tuple[type[Exception], ...]
    retry_backoff: int
    retry_backoff_max: int
    retry_jitter: bool
    max_retries: int


# The options of every task that runs a leased job: retries cover transient errors only.
LEASED_TASK: Final[_LeasedTaskOptions] = {
    "bind": True,
    "autoretry_for": TRANSIENT_ERRORS,
    "retry_backoff": 2,
    "retry_backoff_max": 60,
    "retry_jitter": True,
    "max_retries": 5,
}


class Outcome(StrEnum):
    """How one attempt at a leased job ended."""

    COMPLETED = "completed"
    FAILED = "failed"
    SKIPPED = "skipped"  # nothing to do: finished already, or another attempt took over
    BUSY = "busy"  # another attempt holds a live lease; it is acknowledged, not retried


def worker_owner() -> str:
    """A lease owner name unique to this process and call."""
    return f"{socket.gethostname()}:{os.getpid()}:{uuid.uuid4().hex[:8]}"


class LeaseLostError(Exception):
    """Another attempt owns the job now; this worker must stop without writing."""


@dataclass(frozen=True)
class Lease:
    """Ownership of one attempt: the worker *and* the attempt number it claimed."""

    owner: str
    attempt: int


class JobQueue(Protocol):
    def enqueue(self, job_id: uuid.UUID) -> None: ...


class CeleryJobQueue:
    """Sends one task, by name, with the job ID as its only argument."""

    def __init__(self, app: Celery, task_name: str) -> None:
        self.app = app
        self.task_name = task_name

    def enqueue(self, job_id: uuid.UUID) -> None:
        self.app.send_task(self.task_name, args=[str(job_id)])


@dataclass(frozen=True)
class LeasedJobs:
    """The lease protocol over one job table and its status values."""

    table: Table
    pending: str
    running: tuple[str, ...]  # statuses of a claimed job; the first is set by a claim
    completed: str
    failed: str

    @property
    def _c(self) -> Any:
        return self.table.c

    def claim(
        self,
        connection: Connection,
        job_id: uuid.UUID,
        owner: str,
        lease_seconds: int,
        *,
        returning: Sequence[str] = (),
        reset: Mapping[str, Any] | None = None,
    ) -> Row[Any] | None:
        """Take the job if pending, or running with an expired lease; None otherwise."""
        c, now = self._c, func.now()
        return connection.execute(
            update(self.table)
            .where(
                c.id == job_id,
                or_(
                    c.status == self.pending,
                    and_(c.status.in_(self.running), c.lease_expires_at < now),
                ),
            )
            .values(
                status=self.running[0],
                attempts=c.attempts + 1,
                lease_owner=owner,
                lease_expires_at=now + timedelta(seconds=lease_seconds),
                started_at=func.coalesce(c.started_at, now),
                updated_at=now,
                **(reset or {}),
            )
            .returning(c.id, c.attempts, *(c[name] for name in returning))
        ).one_or_none()

    def owned(self, job_id: uuid.UUID, lease: Lease) -> ColumnElement[bool]:
        c = self._c
        return and_(
            c.id == job_id,
            c.lease_owner == lease.owner,
            c.attempts == lease.attempt,
            c.status.in_(self.running),
        )

    def renew(
        self,
        connection: Connection,
        job_id: uuid.UUID,
        lease: Lease,
        lease_seconds: int,
        **values: Any,
    ) -> None:
        """Extend the lease, and lock the job row until the transaction ends.

        Starting every write transaction with this call is what makes fencing
        transactional: it fails unless this attempt owns the job, and a newer attempt
        cannot claim the job while the transaction is open.
        """
        result = connection.execute(
            update(self.table)
            .where(self.owned(job_id, lease))
            .values(
                lease_expires_at=func.now() + timedelta(seconds=lease_seconds),
                updated_at=func.now(),
                **values,
            )
        )
        if result.rowcount == 0:
            raise LeaseLostError(str(job_id))

    def complete(
        self,
        connection: Connection,
        job_id: uuid.UUID,
        lease: Lease,
        *,
        from_status: str | None = None,
        **values: Any,
    ) -> None:
        condition = self.owned(job_id, lease)
        if from_status is not None:
            condition = and_(condition, self._c.status == from_status)
        result = connection.execute(
            update(self.table)
            .where(condition)
            .values(
                status=self.completed,
                lease_owner=None,
                lease_expires_at=None,
                finished_at=func.now(),
                updated_at=func.now(),
                **values,
            )
        )
        if result.rowcount == 0:
            raise LeaseLostError(str(job_id))

    def fail(
        self,
        connection: Connection,
        job_id: uuid.UUID,
        lease: Lease | None,
        *,
        code: str,
        detail: str,
        **values: Any,
    ) -> bool:
        """Mark the job failed. With a lease, only while that attempt owns the job."""
        c = self._c
        condition = (
            self.owned(job_id, lease)
            if lease is not None
            else and_(c.id == job_id, c.status.notin_([self.completed, self.failed]))
        )
        result = connection.execute(
            update(self.table)
            .where(condition)
            .values(
                status=self.failed,
                error_code=code,
                error_detail=detail[:1000],
                lease_owner=None,
                lease_expires_at=None,
                finished_at=func.now(),
                updated_at=func.now(),
                **values,
            )
        )
        return result.rowcount > 0

    def release(self, connection: Connection, job_id: uuid.UUID, lease: Lease) -> None:
        """Expire the lease now, so a retry can claim the job at once."""
        connection.execute(
            update(self.table).where(self.owned(job_id, lease)).values(lease_expires_at=func.now())
        )

    def is_running(self, connection: Connection, job_id: uuid.UUID) -> bool:
        status = connection.scalar(select(self._c.status).where(self._c.id == job_id))
        return status in self.running

    # --- recovery -------------------------------------------------------------------------

    def requeue_stale(
        self,
        engine: Engine,
        queue: JobQueue,
        *,
        grace_seconds: int,
        now: datetime | None = None,
    ) -> tuple[int, int]:
        """Hand over lost jobs; returns (pending, expired) counts actually sent.

        * pending jobs whose last hand-over is older than the grace period;
        * running jobs whose lease expired: at once if nothing handed them over since
          their claim, then again after each grace period if that message was lost too.

        Timestamps are compared with PostgreSQL's clock, which set them.
        """
        c = self._c
        db_now = func.now() if now is None else literal(now, DateTime(timezone=True))
        # The API enqueues when it creates a job, so created_at stands in for a hand-over
        # the reconciler has not recorded.
        handed_over = func.coalesce(c.enqueued_at, c.created_at)
        grace_ended = db_now - timedelta(seconds=grace_seconds)
        pending = self._requeue(
            engine, queue, and_(c.status == self.pending, handed_over < grace_ended)
        )
        expired = self._requeue(
            engine,
            queue,
            and_(
                c.status.in_(self.running),
                c.lease_expires_at < db_now,
                or_(
                    c.enqueued_at.is_(None),  # never handed over since its claim
                    c.enqueued_at < c.lease_expires_at,
                    c.enqueued_at < grace_ended,  # that hand-over was lost too
                ),
            ),
        )
        return pending, expired

    def _requeue(self, engine: Engine, queue: JobQueue, condition: ColumnElement[bool]) -> int:
        c = self._c
        with engine.begin() as connection:
            job_ids = connection.scalars(
                select(c.id)
                .where(condition)
                .order_by(c.created_at)
                .limit(REQUEUE_BATCH)
                .with_for_update(skip_locked=True)
            ).all()
            if job_ids:
                connection.execute(
                    update(self.table).where(c.id.in_(job_ids)).values(enqueued_at=func.now())
                )
        sent = 0
        for job_id in job_ids:
            try:
                queue.enqueue(job_id)
            except Exception:  # broker trouble: retried after the grace period
                logger.warning(
                    "jobs.requeue_failed", table=self.table.name, job_id=str(job_id), exc_info=True
                )
            else:
                sent += 1
        return sent


# --- the runner ---------------------------------------------------------------------------


class Stopwatch:
    """Milliseconds per stage of one attempt."""

    def __init__(self) -> None:
        self.timings: dict[str, int] = {}

    def measure(self, stage: str, started: float) -> None:
        self.timings[stage] = round((time.perf_counter() - started) * 1000)


class JobFailedError(Exception):
    """A classified failure: the job ends as failed, with a stable code."""

    def __init__(self, code: str, detail: str) -> None:
        super().__init__(detail)
        self.code = code
        self.detail = detail


class Claimed(Protocol):
    """What every claimed job carries, whatever else its module adds."""

    @property
    def id(self) -> uuid.UUID: ...

    @property
    def attempts(self) -> int: ...

    @property
    def lease(self) -> Lease: ...


class LeasedPipeline[J: Claimed]:
    """One attempt at a leased job (ADR-0043): what every pipeline does the same way.

    A module states its job table, its logger, the prefix of its log events, its failure
    class and the subject of the ``attempts_exhausted`` text, and implements ``_claim`` and
    ``_process``. ``run`` reaches ``_process``, ``_fail`` and ``_release`` through ``self``,
    so that a subclass can replace them.
    """

    jobs: ClassVar[LeasedJobs]
    logger: ClassVar[Any]  # the module's structlog logger, so that its name stays
    events: ClassVar[str]  # "variants" gives "variants.claimed", "variants.busy", ...
    failure: ClassVar[type[JobFailedError]]
    subject: ClassVar[str]  # "<subject> was attempted N times without finishing"
    unexpected_event: ClassVar[str] = "unexpected_error"
    internal_detail: ClassVar[str] = "an unexpected error occurred; quote the job ID"
    # Whether ``failed`` or ``lease_lost`` is logged after an unexpected error. Ingestion
    # logs neither, and that is kept as it was (TB-13, decision D-2).
    logs_unexpected_outcome: ClassVar[bool] = True

    def __init__(
        self, engine: Engine, owner: str | None, *, lease_seconds: int, max_attempts: int
    ) -> None:
        self.engine = engine
        self.owner = owner or worker_owner()
        self.lease_seconds = lease_seconds
        self.max_attempts = max_attempts

    def run(self, job_id: uuid.UUID) -> Outcome:
        with self.engine.begin() as connection:
            job = self._claim(connection, job_id)
        if job is None:
            with self.engine.connect() as connection:
                busy = self.jobs.is_running(connection, job_id)
            ending = "busy" if busy else "skipped"
            self.logger.info(f"{self.events}.{ending}", job_id=str(job_id))
            return Outcome.BUSY if busy else Outcome.SKIPPED
        log = self.logger.bind(job_id=str(job_id), **self._log_context(job), attempt=job.attempts)
        log.info(f"{self.events}.claimed")
        try:
            if job.attempts > self.max_attempts:
                raise self.failure(
                    "attempts_exhausted",
                    f"{self.subject} was attempted {job.attempts - 1} times without finishing",
                )
            self._process(job)
        except self.failure as failure:
            if not self._fail(job, failure):
                log.warning(f"{self.events}.lease_lost")
                return Outcome.SKIPPED
            log.info(f"{self.events}.failed", code=failure.code)
            return Outcome.FAILED
        except LeaseLostError:
            log.warning(f"{self.events}.lease_lost")
            return Outcome.SKIPPED
        except TRANSIENT_ERRORS:
            log.warning(f"{self.events}.transient_error", exc_info=True)
            self._release(job)
            raise
        except Exception:
            log.exception(f"{self.events}.{self.unexpected_event}")
            internal = self.failure("internal_error", self.internal_detail)
            owned = self._fail(job, internal)
            if self.logs_unexpected_outcome and owned:
                log.info(f"{self.events}.failed", code=internal.code)
            elif self.logs_unexpected_outcome:
                log.warning(f"{self.events}.lease_lost")
            return Outcome.FAILED if owned else Outcome.SKIPPED
        log.info(f"{self.events}.completed")
        return Outcome.COMPLETED

    # --- what a module provides -----------------------------------------------------------

    def _claim(self, connection: Connection, job_id: uuid.UUID) -> J | None:
        """The module's own claim, with the columns its job needs."""
        raise NotImplementedError

    def _process(self, job: J) -> None:
        """Everything the job reads, checks, computes and publishes."""
        raise NotImplementedError

    def _log_context(self, job: J) -> dict[str, Any]:
        """Fields bound to every event of the attempt, between the job ID and the attempt."""
        return {}

    # --- the lease ------------------------------------------------------------------------

    @contextmanager
    def _fenced(self, job: J, **values: Any) -> Iterator[Connection]:
        """A write transaction that starts with the renewal of the lease."""
        with self.engine.begin() as connection:
            self._renew(connection, job, **values)
            yield connection

    def _renew(self, connection: Connection, job: J, **values: Any) -> None:
        self.jobs.renew(connection, job.id, job.lease, self.lease_seconds, **values)

    def _heartbeat(self, job: J) -> None:
        with self._fenced(job):
            pass

    def _throttled_heartbeat(self, job: J) -> Callable[[], None]:
        """Renews the lease when some time has passed since the last renewal: every few
        seconds, and well before a short lease runs out. A lost lease ends the computation."""
        interval = min(_RENEWAL_SECONDS, self.lease_seconds / 4)
        renewed = time.monotonic()

        def progress() -> None:
            nonlocal renewed
            if time.monotonic() - renewed >= interval:
                self._heartbeat(job)
                renewed = time.monotonic()

        return progress

    def _fail(self, job: J, failure: JobFailedError) -> bool:
        """Mark the job failed; False when this attempt no longer owned it."""
        with self.engine.begin() as connection:
            return self.jobs.fail(
                connection, job.id, job.lease, code=failure.code, detail=failure.detail
            )

    def _release(self, job: J) -> None:
        """After a transient error: the retry can claim the job at once."""
        with self.engine.begin() as connection:
            self.jobs.release(connection, job.id, job.lease)
