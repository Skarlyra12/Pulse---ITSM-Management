"""Tables owned by Event Log Management (ADR-0014).

A ``Dataset`` is one imported event log. It is written while ``staging``, becomes visible
when ``published``, and never changes afterwards; database triggers enforce that. Events
belong to exactly one dataset and are never updated.
"""

import uuid
from datetime import datetime
from enum import StrEnum
from typing import Any

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from pulse.database import Base


class DatasetState(StrEnum):
    STAGING = "staging"
    PUBLISHED = "published"


class SourceFormat(StrEnum):
    CSV = "csv"
    JSON = "json"
    XES = "xes"


class Lifecycle(StrEnum):
    """The XES standard lifecycle model (IEEE 1849, ``lifecycle:transition``)."""

    SCHEDULE = "schedule"
    ASSIGN = "assign"
    REASSIGN = "reassign"
    START = "start"
    SUSPEND = "suspend"
    RESUME = "resume"
    COMPLETE = "complete"
    AUTOSKIP = "autoskip"
    MANUALSKIP = "manualskip"
    WITHDRAW = "withdraw"
    ATE_ABORT = "ate_abort"
    PI_ABORT = "pi_abort"
    UNKNOWN = "unknown"


def _enum(enum: type[StrEnum], name: str) -> Enum:
    # VARCHAR + CHECK instead of a native enum: adding a value is a plain migration.
    return Enum(
        enum,
        name=name,
        native_enum=False,
        create_constraint=True,
        length=16,
        values_callable=lambda members: [member.value for member in members],
    )


def event_id_for(dataset_id: uuid.UUID, source_sequence: int) -> uuid.UUID:
    """Deterministic event identity: the same record of the same dataset always gets the
    same ID, so re-running an interrupted import cannot create a second copy."""
    return uuid.uuid5(dataset_id, str(source_sequence))


class Dataset(Base):
    __tablename__ = "dataset"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    version: Mapped[int | None] = mapped_column(Integer)
    state: Mapped[DatasetState] = mapped_column(_enum(DatasetState, "dataset_state"))
    source_filename: Mapped[str] = mapped_column(String(255))
    source_format: Mapped[SourceFormat] = mapped_column(_enum(SourceFormat, "source_format"))
    source_sha256: Mapped[str] = mapped_column(String(64))
    source_bytes: Mapped[int] = mapped_column(BigInteger)
    ingestion_settings: Mapped[dict[str, Any]] = mapped_column(JSONB)
    parser_version: Mapped[str] = mapped_column(String(64))
    event_count: Mapped[int | None] = mapped_column(Integer)
    case_count: Mapped[int | None] = mapped_column(Integer)
    activity_count: Mapped[int | None] = mapped_column(Integer)
    earliest_timestamp: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    latest_timestamp: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    __table_args__ = (
        UniqueConstraint("name", "version"),
        CheckConstraint(
            "(state = 'published') = (version IS NOT NULL AND published_at IS NOT NULL)",
            name="published_has_version",
        ),
    )


class Event(Base):
    __tablename__ = "event"

    event_id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True)
    dataset_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("dataset.id", ondelete="CASCADE"))
    source_sequence: Mapped[int] = mapped_column(Integer)
    # "C" collation: canonical order is byte (code point) order on every server,
    # independent of the database's locale (ADR-0014).
    case_id: Mapped[str] = mapped_column(Text(collation="C"))
    activity: Mapped[str] = mapped_column(Text(collation="C"))
    timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    resource: Mapped[str | None] = mapped_column(Text)
    lifecycle: Mapped[Lifecycle | None] = mapped_column(_enum(Lifecycle, "lifecycle"))
    attributes: Mapped[dict[str, Any] | None] = mapped_column(JSONB)

    __table_args__ = (
        UniqueConstraint("dataset_id", "source_sequence"),
        CheckConstraint("source_sequence >= 1", name="source_sequence_positive"),
        # Canonical trace order: (case, time, source position). See ADR-0014.
        Index("ix_event_trace_order", "dataset_id", "case_id", "timestamp", "source_sequence"),
        # Provenance by activity (ADR-0020): an activity's events, already in trace order.
        Index(
            "ix_event_activity", "dataset_id", "activity", "case_id", "timestamp", "source_sequence"
        ),
    )


class DatasetLineage(Base):
    """The last version number ever assigned to a dataset name.

    Versions are allocated here, never from the surviving datasets, so deleting the
    newest version cannot make its number available again (ADR-0014).
    """

    __tablename__ = "dataset_lineage"

    name: Mapped[str] = mapped_column(String(200), primary_key=True)
    last_version: Mapped[int] = mapped_column(Integer)
