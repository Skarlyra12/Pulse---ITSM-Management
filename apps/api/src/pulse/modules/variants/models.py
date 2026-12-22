"""Persistence for the variant explorer (ADR-0040).

Migration 1 (``variant_grouping``) adds five tables:

* ``variant_job``: one request for a computation of any ``kind``, with the lease columns that
  ``pulse.leasing`` expects. At most one live (non-failed) job per cache key. A job names the
  grouping it reads (comparison, clustering) without a foreign key, and its outcome not at all:
  the outcome's ID is the UUIDv5 of the job's cache key.
* ``variant_grouping`` and its three tables: one immutable result (no UPDATE, by trigger),
  deleted only with its dataset, by cascade.
  - ``variant_activity``: the names behind the activity numbers, and how often each is a step;
  - ``variant``: each distinct sequence, its counts and its place in the ranking;
  - ``variant_case``: the assignment of every case to its variant, with the case's start and end.

Migration 2 (``variant_comparison``) adds two tables, immutable in the same way:

* ``variant_comparison``: one result, with both filters in their canonical form;
* ``variant_comparison_item``: each variant with a selected case on either side, in display
  order. It names a variant by number, without a foreign key (ADR-0040).

Migration 3 (``variant_clustering``) adds two tables, immutable in the same way:

* ``variant_clustering``: one result, with its budgets, its scope and why there are no clusters;
* ``variant_cluster_member``: the representative of each variant taking part, for each threshold.
  Variants are named by number, without a foreign key (ADR-0040). What was left out is not a
  table: it follows from the grouping, the budgets and ``min_cases``.

Whole numbers name activities and variants inside one grouping, so a sequence costs four bytes
a step. Times are whole microseconds since the Unix epoch, UTC (``*_us``). Text that is sorted or
compared has collation ``"C"``, which is UTF-8 byte order.
"""

import uuid
from datetime import datetime
from enum import StrEnum
from typing import Any

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    Enum,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    SmallInteger,
    String,
    Text,
    Uuid,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import Mapped, mapped_column

from pulse.database import Base


class VariantStatus(StrEnum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"


class VariantKind(StrEnum):
    """All three from the start, so that later migrations do not alter ``variant_job``."""

    GROUPING = "grouping"
    COMPARISON = "comparison"
    CLUSTERING = "clustering"


def _enum(members: type[StrEnum], name: str) -> Enum:
    return Enum(
        members,
        name=name,
        native_enum=False,
        create_constraint=True,
        length=16,
        values_callable=lambda found: [member.value for member in found],
    )


class VariantJob(Base):
    __tablename__ = "variant_job"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True)
    dataset_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("dataset.id", ondelete="CASCADE"))
    kind: Mapped[VariantKind] = mapped_column(_enum(VariantKind, "variant_kind"))
    # The input of a comparison or a clustering. Not a foreign key (ADR-0040).
    grouping_id: Mapped[uuid.UUID | None] = mapped_column(Uuid)
    status: Mapped[VariantStatus] = mapped_column(_enum(VariantStatus, "variant_status"))
    cache_key: Mapped[str] = mapped_column(String(64))
    dataset_fingerprint: Mapped[str] = mapped_column(String(64))
    algorithm: Mapped[str] = mapped_column(String(32))
    algorithm_version: Mapped[str] = mapped_column(String(32))
    config: Mapped[dict[str, Any]] = mapped_column(JSONB)
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    lease_owner: Mapped[str | None] = mapped_column(String(128))
    lease_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    error_code: Mapped[str | None] = mapped_column(String(64))
    error_detail: Mapped[str | None] = mapped_column(Text)
    # Execution measurements (milliseconds per stage). Never in an identity or a checksum.
    timings: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    enqueued_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    __table_args__ = (
        Index(
            "uq_variant_job_live_cache_key",
            "cache_key",
            unique=True,
            postgresql_where=text("status <> 'failed'"),
        ),
        Index("ix_variant_job_dataset_created", "dataset_id", "created_at"),
    )


class VariantGrouping(Base):
    __tablename__ = "variant_grouping"

    # uuid5 of the cache key: the same inputs always name the same result.
    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True)
    dataset_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("dataset.id", ondelete="CASCADE"))
    cache_key: Mapped[str] = mapped_column(String(64), unique=True)
    dataset_fingerprint: Mapped[str] = mapped_column(String(64))
    checksum: Mapped[str] = mapped_column(String(64))  # SHA-256 of the canonical result
    algorithm: Mapped[str] = mapped_column(String(32))
    algorithm_version: Mapped[str] = mapped_column(String(32))
    schema_version: Mapped[int] = mapped_column(Integer)
    config: Mapped[dict[str, Any]] = mapped_column(JSONB)
    events: Mapped[int] = mapped_column(BigInteger)
    steps: Mapped[int] = mapped_column(BigInteger)
    other_events: Mapped[dict[str, Any]] = mapped_column(JSONB)  # by lifecycle value
    cases: Mapped[int] = mapped_column(Integer)
    cases_with_steps: Mapped[int] = mapped_column(Integer)
    cases_with_other_events: Mapped[int] = mapped_column(Integer)
    order_dependent_cases: Mapped[int] = mapped_column(Integer)
    variants: Mapped[int] = mapped_column(Integer)
    activities: Mapped[int] = mapped_column(Integer)
    library_versions: Mapped[dict[str, Any]] = mapped_column(JSONB)  # not in the checksum
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (
        Index("ix_variant_grouping_dataset_created", "dataset_id", "created_at", "id"),
    )


class VariantActivity(Base):
    __tablename__ = "variant_activity"

    grouping_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("variant_grouping.id", ondelete="CASCADE"), primary_key=True
    )
    number: Mapped[int] = mapped_column(Integer, primary_key=True)  # byte order, from 1
    activity: Mapped[str] = mapped_column(Text(collation="C"))
    steps: Mapped[int] = mapped_column(BigInteger)  # 0: the activity never completes
    other_events: Mapped[int] = mapped_column(BigInteger)

    __table_args__ = (
        Index("uq_variant_activity_activity", "grouping_id", "activity", unique=True),
    )


class Variant(Base):
    __tablename__ = "variant"

    grouping_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("variant_grouping.id", ondelete="CASCADE"), primary_key=True
    )
    number: Mapped[int] = mapped_column(Integer, primary_key=True)  # sorted sequences, from 1
    position: Mapped[int] = mapped_column(Integer)  # the ranking (ADR-0039)
    rank: Mapped[int] = mapped_column(Integer)
    tied: Mapped[bool] = mapped_column(Boolean)
    cases: Mapped[int] = mapped_column(Integer)
    order_dependent_cases: Mapped[int] = mapped_column(Integer)
    step_count: Mapped[int] = mapped_column(Integer)
    # The ends of ``steps``, so that a filter does not have to read a long array.
    first_activity: Mapped[int] = mapped_column(Integer)
    last_activity: Mapped[int] = mapped_column(Integer)
    steps: Mapped[list[int]] = mapped_column(ARRAY(Integer))  # activity numbers, in order

    __table_args__ = (Index("uq_variant_position", "grouping_id", "position", unique=True),)


class VariantCase(Base):
    __tablename__ = "variant_case"

    grouping_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("variant_grouping.id", ondelete="CASCADE"), primary_key=True
    )
    case_id: Mapped[str] = mapped_column(Text(collation="C"), primary_key=True)
    variant_number: Mapped[int | None] = mapped_column(Integer)  # null: the case has no step
    started_us: Mapped[int] = mapped_column(BigInteger)  # earliest event of any lifecycle
    ended_us: Mapped[int] = mapped_column(BigInteger)  # latest event: only shown
    other_events: Mapped[int] = mapped_column(Integer)
    # Sizes of the case's instants in order, set only for an order-dependent case.
    instants: Mapped[list[int] | None] = mapped_column(ARRAY(Integer))

    __table_args__ = (
        ForeignKeyConstraint(
            ["grouping_id", "variant_number"],
            ["variant.grouping_id", "variant.number"],
            ondelete="CASCADE",
        ),
        Index("ix_variant_case_variant", "grouping_id", "variant_number", "case_id"),
    )


class VariantComparison(Base):
    __tablename__ = "variant_comparison"

    # uuid5 of the cache key: the same inputs always name the same result.
    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True)
    grouping_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("variant_grouping.id", ondelete="CASCADE")
    )
    cache_key: Mapped[str] = mapped_column(String(64), unique=True)
    checksum: Mapped[str] = mapped_column(String(64))  # SHA-256 of the canonical result
    algorithm: Mapped[str] = mapped_column(String(32))
    algorithm_version: Mapped[str] = mapped_column(String(32))
    schema_version: Mapped[int] = mapped_column(Integer)
    filter_a: Mapped[dict[str, Any]] = mapped_column(JSONB)  # canonical (ADR-0041)
    filter_b: Mapped[dict[str, Any]] = mapped_column(JSONB)
    max_steps: Mapped[int] = mapped_column(BigInteger)
    compared_steps: Mapped[int] = mapped_column(BigInteger)
    limit_reached: Mapped[bool] = mapped_column(Boolean)
    totals: Mapped[dict[str, Any]] = mapped_column(JSONB)
    library_versions: Mapped[dict[str, Any]] = mapped_column(JSONB)  # not in the checksum
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (
        Index("ix_variant_comparison_grouping_created", "grouping_id", "created_at", "id"),
    )


class VariantComparisonItem(Base):
    __tablename__ = "variant_comparison_item"

    comparison_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("variant_comparison.id", ondelete="CASCADE"), primary_key=True
    )
    place: Mapped[int] = mapped_column(Integer, primary_key=True)  # display order, from 1
    variant_number: Mapped[int] = mapped_column(Integer)  # no foreign key (ADR-0040)
    change: Mapped[str] = mapped_column(String(16))
    a_cases: Mapped[int] = mapped_column(Integer)
    b_cases: Mapped[int] = mapped_column(Integer)
    a_order_dependent: Mapped[int] = mapped_column(Integer)
    b_order_dependent: Mapped[int] = mapped_column(Integer)
    could_be: Mapped[int | None] = mapped_column(Integer)  # set exactly when undetermined
    unsure: Mapped[bool] = mapped_column(Boolean)  # only a common variant can be

    __table_args__ = (
        CheckConstraint(
            "change IN ('common', 'only_in_a', 'only_in_b', 'undetermined', 'not_checked')",
            name="change",
        ),
        CheckConstraint("(could_be IS NOT NULL) = (change = 'undetermined')", name="could_be"),
        CheckConstraint("NOT unsure OR change = 'common'", name="unsure"),
        Index("uq_variant_comparison_item_variant", "comparison_id", "variant_number", unique=True),
    )


class VariantClustering(Base):
    __tablename__ = "variant_clustering"

    # uuid5 of the cache key: the same inputs always name the same result.
    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True)
    grouping_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("variant_grouping.id", ondelete="CASCADE")
    )
    cache_key: Mapped[str] = mapped_column(String(64), unique=True)
    checksum: Mapped[str] = mapped_column(String(64))  # SHA-256 of the canonical result
    algorithm: Mapped[str] = mapped_column(String(32))
    algorithm_version: Mapped[str] = mapped_column(String(32))
    schema_version: Mapped[int] = mapped_column(Integer)
    max_variants: Mapped[int] = mapped_column(Integer)  # the budgets (ADR-0042)
    max_steps: Mapped[int] = mapped_column(Integer)
    min_cases: Mapped[int] = mapped_column(Integer)
    unavailable: Mapped[str | None] = mapped_column(String(32))  # why there are no clusters
    scope: Mapped[dict[str, Any]] = mapped_column(JSONB)  # variants and cases of each part
    library_versions: Mapped[dict[str, Any]] = mapped_column(JSONB)  # not in the checksum
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (
        CheckConstraint(
            "unavailable IN ('too_few_variants', 'too_many_distinct')", name="unavailable"
        ),
        Index("ix_variant_clustering_grouping_created", "grouping_id", "created_at", "id"),
    )


class VariantClusterMember(Base):
    __tablename__ = "variant_cluster_member"

    clustering_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("variant_clustering.id", ondelete="CASCADE"), primary_key=True
    )
    max_edits: Mapped[int] = mapped_column(SmallInteger, primary_key=True)
    variant_number: Mapped[int] = mapped_column(Integer, primary_key=True)  # no foreign key
    representative: Mapped[int] = mapped_column(Integer)  # a representative names itself
    distance: Mapped[int] = mapped_column(SmallInteger)

    __table_args__ = (
        CheckConstraint("max_edits BETWEEN 1 AND 3", name="max_edits"),
        CheckConstraint("distance BETWEEN 0 AND max_edits", name="distance"),
        CheckConstraint("(distance = 0) = (variant_number = representative)", name="itself"),
    )
