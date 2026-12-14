"""Persistence for Process Discovery (ADR-0019, ADR-0021).

* ``discovery_job``: one request to discover a model, with the lease columns that
  ``pulse.leasing`` expects. At most one live (non-failed) job per cache key, so
  concurrent identical requests share it.
* ``process_model``, ``process_model_activity``, ``process_model_transition``: immutable
  results (no UPDATE, by trigger), deleted only with their dataset.
"""

import uuid
from datetime import datetime
from enum import StrEnum
from typing import Any

from sqlalchemy import (
    BigInteger,
    DateTime,
    Enum,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    Text,
    Uuid,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from pulse.database import Base


class DiscoveryStatus(StrEnum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"


class DiscoveryJob(Base):
    __tablename__ = "discovery_job"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True)
    dataset_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("dataset.id", ondelete="CASCADE"))
    status: Mapped[DiscoveryStatus] = mapped_column(
        Enum(
            DiscoveryStatus,
            name="discovery_status",
            native_enum=False,
            create_constraint=True,
            length=16,
            values_callable=lambda members: [member.value for member in members],
        )
    )
    cache_key: Mapped[str] = mapped_column(String(64))
    dataset_fingerprint: Mapped[str] = mapped_column(String(64))
    algorithm: Mapped[str] = mapped_column(String(32))
    algorithm_version: Mapped[str] = mapped_column(String(32))
    config: Mapped[dict[str, Any]] = mapped_column(JSONB)
    model_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("process_model.id", ondelete="SET NULL")
    )
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    lease_owner: Mapped[str | None] = mapped_column(String(128))
    lease_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    error_code: Mapped[str | None] = mapped_column(String(64))
    error_detail: Mapped[str | None] = mapped_column(Text)
    # Execution measurements (milliseconds per stage). Never part of a model's identity.
    timings: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    # Last hand-over by the reconciler. NULL: only the API's enqueue at creation.
    enqueued_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    __table_args__ = (
        Index(
            "uq_discovery_job_live_cache_key",
            "cache_key",
            unique=True,
            postgresql_where=text("status <> 'failed'"),
        ),
        Index("ix_discovery_job_dataset_created", "dataset_id", "created_at"),
    )


class ProcessModel(Base):
    __tablename__ = "process_model"

    # uuid5 of the cache key: the same inputs always name the same model.
    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True)
    dataset_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("dataset.id", ondelete="CASCADE"))
    cache_key: Mapped[str] = mapped_column(String(64), unique=True)
    dataset_fingerprint: Mapped[str] = mapped_column(String(64))
    algorithm: Mapped[str] = mapped_column(String(32))
    algorithm_version: Mapped[str] = mapped_column(String(32))
    schema_version: Mapped[int] = mapped_column(Integer)
    config: Mapped[dict[str, Any]] = mapped_column(JSONB)
    events: Mapped[int] = mapped_column(BigInteger)
    cases: Mapped[int] = mapped_column(BigInteger)
    activities: Mapped[int] = mapped_column(Integer)
    transitions: Mapped[int] = mapped_column(Integer)  # distinct directly-follows pairs
    checksum: Mapped[str] = mapped_column(String(64))  # SHA-256 of the canonical result
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (Index("ix_process_model_dataset", "dataset_id", "created_at"),)


class ModelActivity(Base):
    __tablename__ = "process_model_activity"

    model_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("process_model.id", ondelete="CASCADE"), primary_key=True
    )
    node_id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True)
    position: Mapped[int] = mapped_column(Integer)  # index in the canonical node order
    rank: Mapped[int] = mapped_column(Integer)  # 1-based: occurrences descending, then position
    activity: Mapped[str] = mapped_column(Text(collation="C"))
    lifecycle: Mapped[str | None] = mapped_column(String(16))
    occurrences: Mapped[int] = mapped_column(BigInteger)
    cases: Mapped[int] = mapped_column(BigInteger)
    starts: Mapped[int] = mapped_column(BigInteger)
    ends: Mapped[int] = mapped_column(BigInteger)

    __table_args__ = (Index("uq_model_activity_rank", "model_id", "rank", unique=True),)


class ModelTransition(Base):
    __tablename__ = "process_model_transition"

    model_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("process_model.id", ondelete="CASCADE"), primary_key=True
    )
    edge_id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True)
    position: Mapped[int] = mapped_column(Integer)  # index in the canonical edge order
    rank: Mapped[int] = mapped_column(Integer)  # 1-based: occurrences descending, then position
    source_node_id: Mapped[uuid.UUID] = mapped_column(Uuid)
    target_node_id: Mapped[uuid.UUID] = mapped_column(Uuid)
    occurrences: Mapped[int] = mapped_column(BigInteger)
    cases: Mapped[int] = mapped_column(BigInteger)

    __table_args__ = (
        ForeignKeyConstraint(
            ["model_id", "source_node_id"],
            ["process_model_activity.model_id", "process_model_activity.node_id"],
            name="fk_process_model_transition_source",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["model_id", "target_node_id"],
            ["process_model_activity.model_id", "process_model_activity.node_id"],
            name="fk_process_model_transition_target",
            ondelete="CASCADE",
        ),
        Index("uq_model_transition_rank", "model_id", "rank", unique=True),
    )
