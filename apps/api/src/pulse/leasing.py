"""Leased background jobs: claims, fencing and recovery for any job table.

Ingestion (ADR-0015) and discovery (ADR-0021) run jobs the same way; this module holds
the shared mechanics, so neither domain module depends on the other. A job table needs
the columns ``id``, ``status``, ``attempts``, ``lease_owner``, ``lease_expires_at``,
``enqueued_at``, ``created_at``, ``updated_at``, ``started_at``, ``finished_at``,
``error_code`` and ``error_detail``.

* **Claim.** One conditional ``UPDATE … RETURNING``: a job is claimable when pending, or
  running with an expired lease. Exactly one concurrent claimant wins, and every claim
  increments ``attempts``.
* **Fencing.** ``Lease(owner, attempt)`` is the token. Every write by a worker is
  conditional on it, so a stale worker, even one reusing an owner name, cannot write
  once a newer attempt has claimed the job.
* **Recovery.** ``requeue_stale`` hands over jobs whose message was lost or whose worker
  died, recording each hand-over before sending it. Delivery is at least once; claims
  make processing idempotent.

Callers own transactions. Synchronous, for workers.
"""

import os
import socket
import uuid
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import StrEnum
from typing import Any, Protocol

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
