"""Persistence for Process Analytics (ADR-0030, ADR-0032).

* ``analytics_job``: one request for a computation, with the lease columns that
  ``pulse.leasing`` expects. At most one live (non-failed) job per cache key.
* ``analytics_result`` and its tables: immutable results (no UPDATE, by trigger),
  deleted only with their dataset or model.
  - ``analytics_transition``: elapsed-time statistics per model transition;
  - ``analytics_activity``: executions, rework, processing and waiting per activity;
  - ``analytics_case``: one row per case, the observations behind throughput, spans and
    case rework;
  - ``analytics_execution``: one row per paired execution or unpairable lifecycle event;
  - ``analytics_rework``: each activity repeated within a case, and how often.

Times are stored as they are computed: whole microseconds since the Unix epoch, UTC
(``*_us`` columns). Event references are event IDs of Event Log Management.
"""

import uuid
from datetime import datetime
from enum import StrEnum
from typing import Any

from sqlalchemy import (
    BigInteger,
    Boolean,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    Uuid,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from pulse.database import Base


class AnalyticsStatus(StrEnum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"


class AnalyticsJob(Base):
    __tablename__ = "analytics_job"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True)
    dataset_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("dataset.id", ondelete="CASCADE"))
    model_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("process_model.id", ondelete="CASCADE"))
    status: Mapped[AnalyticsStatus] = mapped_column(
        Enum(
            AnalyticsStatus,
            name="analytics_status",
            native_enum=False,
            create_constraint=True,
            length=16,
            values_callable=lambda members: [member.value for member in members],
        )
    )
    cache_key: Mapped[str] = mapped_column(String(64))
    dataset_fingerprint: Mapped[str] = mapped_column(String(64))
    model_checksum: Mapped[str] = mapped_column(String(64))
    algorithm: Mapped[str] = mapped_column(String(32))
    algorithm_version: Mapped[str] = mapped_column(String(32))
    config: Mapped[dict[str, Any]] = mapped_column(JSONB)
    result_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("analytics_result.id", ondelete="SET NULL")
    )
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    lease_owner: Mapped[str | None] = mapped_column(String(128))
    lease_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    error_code: Mapped[str | None] = mapped_column(String(64))
    error_detail: Mapped[str | None] = mapped_column(Text)
    # Execution measurements (milliseconds per stage, peak memory). Never in an identity.
    timings: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    enqueued_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    __table_args__ = (
        Index(
            "uq_analytics_job_live_cache_key",
            "cache_key",
            unique=True,
            postgresql_where=text("status <> 'failed'"),
        ),
        Index("ix_analytics_job_model_created", "model_id", "created_at"),
    )


class AnalyticsResult(Base):
    __tablename__ = "analytics_result"

    # uuid5 of the cache key: the same inputs always name the same result.
    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True)
    dataset_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("dataset.id", ondelete="CASCADE"))
    model_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("process_model.id", ondelete="CASCADE"))
    cache_key: Mapped[str] = mapped_column(String(64), unique=True)
    dataset_fingerprint: Mapped[str] = mapped_column(String(64))
    model_checksum: Mapped[str] = mapped_column(String(64))
    algorithm: Mapped[str] = mapped_column(String(32))
    algorithm_version: Mapped[str] = mapped_column(String(32))
    schema_version: Mapped[int] = mapped_column(Integer)
    config: Mapped[dict[str, Any]] = mapped_column(JSONB)
    summary: Mapped[dict[str, Any]] = mapped_column(JSONB)
    case_throughput: Mapped[dict[str, Any]] = mapped_column(JSONB)
    observed_span: Mapped[dict[str, Any]] = mapped_column(JSONB)
    checksum: Mapped[str] = mapped_column(String(64))  # SHA-256 of the canonical result
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (Index("ix_analytics_result_model", "model_id", "created_at"),)


class TransitionMetricRow(Base):
    __tablename__ = "analytics_transition"

    result_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("analytics_result.id", ondelete="CASCADE"), primary_key=True
    )
    edge_id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True)
    position: Mapped[int] = mapped_column(Integer)  # the model's canonical edge order
    source_node_id: Mapped[uuid.UUID] = mapped_column(Uuid)
    target_node_id: Mapped[uuid.UUID] = mapped_column(Uuid)
    pairs: Mapped[int] = mapped_column(BigInteger)
    zero: Mapped[int] = mapped_column(BigInteger)
    min_us: Mapped[int] = mapped_column(BigInteger)
    max_us: Mapped[int] = mapped_column(BigInteger)
    median_us: Mapped[int] = mapped_column(BigInteger)
    mean_us: Mapped[int] = mapped_column(BigInteger)
    p90_us: Mapped[int] = mapped_column(BigInteger)
    p95_us: Mapped[int] = mapped_column(BigInteger)
    total_us: Mapped[int] = mapped_column(Numeric(40, 0))
    histogram: Mapped[list[int]] = mapped_column(JSONB)

    __table_args__ = (
        Index("uq_analytics_transition_position", "result_id", "position", unique=True),
    )


class ActivityMetricRow(Base):
    __tablename__ = "analytics_activity"

    result_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("analytics_result.id", ondelete="CASCADE"), primary_key=True
    )
    activity: Mapped[str] = mapped_column(Text(collation="C"), primary_key=True)
    position: Mapped[int] = mapped_column(Integer)  # byte order of the activity name
    executions: Mapped[int] = mapped_column(BigInteger)
    cases: Mapped[int] = mapped_column(BigInteger)
    rework_cases: Mapped[int] = mapped_column(BigInteger)
    extra_executions: Mapped[int] = mapped_column(BigInteger)
    lifecycle_recorded: Mapped[bool] = mapped_column(Boolean)
    processing: Mapped[dict[str, Any]] = mapped_column(JSONB)
    waiting: Mapped[dict[str, Any]] = mapped_column(JSONB)

    __table_args__ = (
        Index("uq_analytics_activity_position", "result_id", "position", unique=True),
    )


class CaseRow(Base):
    __tablename__ = "analytics_case"

    result_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("analytics_result.id", ondelete="CASCADE"), primary_key=True
    )
    case_id: Mapped[str] = mapped_column(Text(collation="C"), primary_key=True)
    events: Mapped[int] = mapped_column(Integer)
    first_event_id: Mapped[uuid.UUID] = mapped_column(Uuid)
    first_activity: Mapped[str] = mapped_column(Text)
    first_us: Mapped[int] = mapped_column(BigInteger)
    last_event_id: Mapped[uuid.UUID] = mapped_column(Uuid)
    last_activity: Mapped[str] = mapped_column(Text)
    last_us: Mapped[int] = mapped_column(BigInteger)
    span_us: Mapped[int] = mapped_column(BigInteger)
    status: Mapped[str] = mapped_column(String(16))
    status_reason: Mapped[str | None] = mapped_column(String(32))
    rework_executions: Mapped[int] = mapped_column(Integer)

    __table_args__ = (
        Index("ix_analytics_case_status", "result_id", "status", "case_id"),
        Index("ix_analytics_case_span", "result_id", text("span_us DESC"), "case_id"),
    )


class ExecutionRow(Base):
    __tablename__ = "analytics_execution"

    result_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("analytics_result.id", ondelete="CASCADE"), primary_key=True
    )
    position: Mapped[int] = mapped_column(Integer, primary_key=True)  # canonical order
    case_id: Mapped[str] = mapped_column(Text(collation="C"))
    activity: Mapped[str] = mapped_column(Text(collation="C"))
    status: Mapped[str] = mapped_column(String(16))
    reason: Mapped[str | None] = mapped_column(String(32))
    start_event_id: Mapped[uuid.UUID | None] = mapped_column(Uuid)
    start_us: Mapped[int | None] = mapped_column(BigInteger)
    start_resource: Mapped[str | None] = mapped_column(Text)
    complete_event_id: Mapped[uuid.UUID | None] = mapped_column(Uuid)
    complete_us: Mapped[int | None] = mapped_column(BigInteger)
    complete_resource: Mapped[str | None] = mapped_column(Text)
    duration_us: Mapped[int | None] = mapped_column(BigInteger)
    previous_event_id: Mapped[uuid.UUID | None] = mapped_column(Uuid)
    previous_us: Mapped[int | None] = mapped_column(BigInteger)
    waiting_us: Mapped[int | None] = mapped_column(BigInteger)

    __table_args__ = (
        Index("ix_analytics_execution_activity", "result_id", "activity", "position"),
    )


class ReworkRow(Base):
    __tablename__ = "analytics_rework"

    result_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("analytics_result.id", ondelete="CASCADE"), primary_key=True
    )
    activity: Mapped[str] = mapped_column(Text(collation="C"), primary_key=True)
    case_id: Mapped[str] = mapped_column(Text(collation="C"), primary_key=True)
    executions: Mapped[int] = mapped_column(Integer)
