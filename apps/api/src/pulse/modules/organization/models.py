"""Persistence for organisational analyses and SLA evaluations (ADR-0047 to ADR-0050).

One migration adds nine tables:

* ``organization_job``: one request, of either kind, with the lease columns that
  ``pulse.leasing`` expects. At most one live (non-failed) job per cache key. It names its rule
  without a foreign key, so that a failed job does not keep a rule from being deleted; a deletion
  is refused while a live one does.
* ``organization_result`` and its four tables: one immutable analysis.
  - ``organization_resource``: the name behind each resource number, and the resource's counts;
  - ``organization_pair``: each pair of resources with a common case;
  - ``organization_case``: the steps, resources and returns of every case;
  - ``organization_handover``: each handover, with the two records it rests on.
* ``sla_rule``: one imported rule, which belongs to no dataset. It leaves only by the API's
  ``DELETE``, while nothing names it.
* ``sla_result`` and ``sla_case``: one immutable evaluation, with the verdict of every case.

No row of the eight tables that are not the job can be updated (triggers). Everything but a rule
hangs from the dataset by cascade; an evaluation refers to its rule with a foreign key that
refuses the rule's deletion. The canonical document of a rule is ``Text`` and not ``jsonb``,
which does not keep the bytes that the checksum is taken of.

Every total of a result is a column of it: nothing of a result is counted per request. Text that
is sorted or compared has collation ``"C"``, which is UTF-8 byte order. The name of a resource
has no index and no constraint, and leaves the API only through ``pulse.pseudonyms``.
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
    String,
    Text,
    Uuid,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import Mapped, mapped_column

from pulse.database import Base


class OrganizationKind(StrEnum):
    ORGANIZATION = "organization"
    SLA = "sla"


class OrganizationStatus(StrEnum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"


class OrganizationJob(Base):
    __tablename__ = "organization_job"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True)
    dataset_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("dataset.id", ondelete="CASCADE"))
    kind: Mapped[OrganizationKind] = mapped_column(
        Enum(
            OrganizationKind,
            name="organization_kind",
            native_enum=False,
            create_constraint=True,
            length=16,
            values_callable=lambda found: [member.value for member in found],
        )
    )
    rule_id: Mapped[uuid.UUID | None] = mapped_column(Uuid)  # not a foreign key (ADR-0050)
    rule_checksum: Mapped[str | None] = mapped_column(String(64))  # what was requested
    status: Mapped[OrganizationStatus] = mapped_column(
        Enum(
            OrganizationStatus,
            name="organization_status",
            native_enum=False,
            create_constraint=True,
            length=16,
            values_callable=lambda found: [member.value for member in found],
        )
    )
    cache_key: Mapped[str] = mapped_column(String(64))
    dataset_fingerprint: Mapped[str] = mapped_column(String(64))
    algorithm: Mapped[str] = mapped_column(String(32))
    algorithm_version: Mapped[str] = mapped_column(String(32))
    config: Mapped[dict[str, Any]] = mapped_column(JSONB)
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    lease_owner: Mapped[str | None] = mapped_column(String(128))
    lease_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    error_code: Mapped[str | None] = mapped_column(String(64))
    error_detail: Mapped[str | None] = mapped_column(Text)  # the fixed text of its code
    # Execution measurements (milliseconds per stage). Never in an identity or a checksum.
    timings: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    enqueued_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    __table_args__ = (
        CheckConstraint(
            "(kind = 'sla') = (rule_id IS NOT NULL)"
            " AND (kind = 'sla') = (rule_checksum IS NOT NULL)",
            name="rule_of_kind",
        ),
        Index(
            "uq_organization_job_live_cache_key",
            "cache_key",
            unique=True,
            postgresql_where=text("status <> 'failed'"),
        ),
        Index("ix_organization_job_dataset_created", "dataset_id", "created_at"),
    )


class OrganizationResult(Base):
    __tablename__ = "organization_result"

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
    attributed_steps: Mapped[int] = mapped_column(BigInteger)  # steps that name a resource
    other_events: Mapped[dict[str, Any]] = mapped_column(JSONB)  # by lifecycle value
    cases: Mapped[int] = mapped_column(Integer)
    cases_without_steps: Mapped[int] = mapped_column(Integer)
    cases_with_other_events: Mapped[int] = mapped_column(Integer)
    cases_without_resource: Mapped[int] = mapped_column(Integer)
    cases_with_unattributed_step: Mapped[int] = mapped_column(Integer)
    resources: Mapped[int] = mapped_column(Integer)
    pairs: Mapped[int] = mapped_column(Integer)  # pairs of resources with a common case
    handover_pairs: Mapped[int] = mapped_column(Integer)  # ordered pairs with a handover
    handovers: Mapped[int] = mapped_column(BigInteger)
    same_resource: Mapped[int] = mapped_column(BigInteger)
    resource_not_recorded: Mapped[int] = mapped_column(BigInteger)
    order_not_recorded: Mapped[int] = mapped_column(BigInteger)
    cases_with_handover: Mapped[int] = mapped_column(Integer)
    cases_with_same_resource: Mapped[int] = mapped_column(Integer)
    cases_with_resource_not_recorded: Mapped[int] = mapped_column(Integer)
    cases_with_order_not_recorded: Mapped[int] = mapped_column(Integer)
    cases_returning: Mapped[int] = mapped_column(Integer)
    cases_return_order_not_recorded: Mapped[int] = mapped_column(Integer)
    cases_not_returning: Mapped[int] = mapped_column(Integer)
    library_versions: Mapped[dict[str, Any]] = mapped_column(JSONB)  # not in the checksum
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (
        CheckConstraint(
            "handovers + same_resource + resource_not_recorded + order_not_recorded"
            " = steps - (cases - cases_without_steps)",
            name="neighbouring_classes",
        ),
        CheckConstraint(
            "cases_returning + cases_return_order_not_recorded + cases_not_returning"
            " + cases_without_resource = cases - cases_without_steps",
            name="return_classes",
        ),
        CheckConstraint("attributed_steps <= steps", name="attributed_steps"),
        CheckConstraint(
            "greatest(cases_with_handover, cases_with_same_resource,"
            " cases_with_resource_not_recorded, cases_with_order_not_recorded)"
            " <= cases - cases_without_steps",
            name="cases_of_classes",
        ),
        CheckConstraint(
            "(handovers = 0 OR cases_with_handover > 0)"
            " AND (same_resource = 0 OR cases_with_same_resource > 0)"
            " AND (resource_not_recorded = 0 OR cases_with_resource_not_recorded > 0)"
            " AND (order_not_recorded = 0 OR cases_with_order_not_recorded > 0)",
            name="classes_have_cases",
        ),
        Index("ix_organization_result_dataset_created", "dataset_id", "created_at", "id"),
    )


class OrganizationResource(Base):
    __tablename__ = "organization_resource"

    result_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("organization_result.id", ondelete="CASCADE"), primary_key=True
    )
    # From 1, by first appearance (ADR-0047).
    number: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=False)
    name: Mapped[str] = mapped_column(Text)  # as imported; no index and no constraint on it
    steps: Mapped[int] = mapped_column(BigInteger)
    cases: Mapped[int] = mapped_column(Integer)
    handovers_out: Mapped[int] = mapped_column(BigInteger)
    handovers_in: Mapped[int] = mapped_column(BigInteger)
    partners: Mapped[int] = mapped_column(Integer)
    cases_returned_to: Mapped[int] = mapped_column(Integer)
    cases_may_return_to: Mapped[int] = mapped_column(Integer)


class OrganizationPair(Base):
    __tablename__ = "organization_pair"

    result_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("organization_result.id", ondelete="CASCADE"), primary_key=True
    )
    a: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=False)
    b: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=False)
    handovers_ab: Mapped[int] = mapped_column(BigInteger)
    handovers_ba: Mapped[int] = mapped_column(BigInteger)
    handovers: Mapped[int] = mapped_column(BigInteger)  # both directions, for the list's order
    cases: Mapped[int] = mapped_column(Integer)

    __table_args__ = (
        CheckConstraint("a < b", name="smaller_first"),
        CheckConstraint("cases >= 1", name="common_case"),
        Index(
            "ix_organization_pair_list",
            "result_id",
            text("handovers DESC"),
            text("cases DESC"),
            "a",
            "b",
        ),
    )


class OrganizationCase(Base):
    __tablename__ = "organization_case"

    result_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("organization_result.id", ondelete="CASCADE"), primary_key=True
    )
    case_id: Mapped[str] = mapped_column(Text(collation="C"), primary_key=True)
    steps: Mapped[int] = mapped_column(Integer)
    attributed_steps: Mapped[int] = mapped_column(Integer)
    other_events: Mapped[int] = mapped_column(Integer)
    resources: Mapped[list[int]] = mapped_column(ARRAY(Integer))  # ascending
    handovers: Mapped[int] = mapped_column(Integer)
    same_resource: Mapped[int] = mapped_column(Integer)
    resource_not_recorded: Mapped[int] = mapped_column(Integer)
    order_not_recorded: Mapped[int] = mapped_column(Integer)
    returns: Mapped[str | None] = mapped_column(String(20))
    returned_to: Mapped[list[int]] = mapped_column(ARRAY(Integer))  # ascending
    may_return_to: Mapped[list[int]] = mapped_column(ARRAY(Integer))  # ascending

    __table_args__ = (
        CheckConstraint(
            "handovers + same_resource + resource_not_recorded + order_not_recorded"
            " = greatest(steps - 1, 0)",
            name="neighbouring_classes",
        ),
        CheckConstraint(
            "returns IN ('returns', 'order_not_recorded', 'none', 'no_resource')", name="returns"
        ),
        CheckConstraint("(returns IS NULL) = (steps = 0)", name="returns_of_steps"),
        CheckConstraint(
            "(cardinality(returned_to) > 0) = (returns IS NOT DISTINCT FROM 'returns')",
            name="returned_to",
        ),
    )


class OrganizationHandover(Base):
    __tablename__ = "organization_handover"

    result_id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True)
    case_id: Mapped[str] = mapped_column(Text(collation="C"), primary_key=True)
    # The place in the case of the first of the two steps, from 1.
    place: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=False)
    from_number: Mapped[int] = mapped_column(Integer)
    to_number: Mapped[int] = mapped_column(Integer)
    from_record: Mapped[int] = mapped_column(Integer)  # the source_sequence of each step
    to_record: Mapped[int] = mapped_column(Integer)

    __table_args__ = (
        ForeignKeyConstraint(
            ["result_id", "case_id"],
            ["organization_case.result_id", "organization_case.case_id"],
            ondelete="CASCADE",
        ),
        CheckConstraint("from_number <> to_number", name="two_resources"),
        Index(
            "ix_organization_handover_pair",
            "result_id",
            "from_number",
            "to_number",
            "case_id",
            "place",
        ),
    )


class SlaRule(Base):
    __tablename__ = "sla_rule"

    # uuid5 of the checksum: the same content always names the same rule.
    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True)
    name: Mapped[str] = mapped_column(Text)  # a label, fixed by the first import
    format_version: Mapped[int] = mapped_column(Integer)
    document: Mapped[str] = mapped_column(Text)  # the canonical document, byte for byte
    checksum: Mapped[str] = mapped_column(String(64), unique=True)  # SHA-256 of ``document``
    submitted_sha256: Mapped[str] = mapped_column(String(64))  # of the first import's body
    conditions: Mapped[int] = mapped_column(Integer)
    within_seconds: Mapped[int] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (
        CheckConstraint("format_version = 1", name="format_version"),
        Index("ix_sla_rule_created", "created_at", "id"),
    )


class SlaResult(Base):
    __tablename__ = "sla_result"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True)  # uuid5 of the cache key
    dataset_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("dataset.id", ondelete="CASCADE"))
    rule_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("sla_rule.id", ondelete="RESTRICT"))
    cache_key: Mapped[str] = mapped_column(String(64), unique=True)
    dataset_fingerprint: Mapped[str] = mapped_column(String(64))
    rule_checksum: Mapped[str] = mapped_column(String(64))
    checksum: Mapped[str] = mapped_column(String(64))
    algorithm: Mapped[str] = mapped_column(String(32))
    algorithm_version: Mapped[str] = mapped_column(String(32))
    schema_version: Mapped[int] = mapped_column(Integer)
    config: Mapped[dict[str, Any]] = mapped_column(JSONB)
    events: Mapped[int] = mapped_column(BigInteger)
    steps: Mapped[int] = mapped_column(BigInteger)
    cases: Mapped[int] = mapped_column(Integer)
    no_start: Mapped[int] = mapped_column(Integer)
    not_applicable_other_value: Mapped[int] = mapped_column(Integer)
    not_applicable_not_recorded: Mapped[int] = mapped_column(Integer)
    met: Mapped[int] = mapped_column(Integer)
    breached_end_recorded: Mapped[int] = mapped_column(Integer)
    breached_end_not_recorded: Mapped[int] = mapped_column(Integer)
    open: Mapped[int] = mapped_column(Integer)
    undetermined_order: Mapped[int] = mapped_column(Integer)
    # Cases of which the log does not record whether the rule applies: in no other count but
    # ``cases``.
    undetermined_attribute: Mapped[int] = mapped_column(Integer)
    changed_applicable: Mapped[int] = mapped_column(Integer)
    changed_not_applicable: Mapped[int] = mapped_column(Integer)
    library_versions: Mapped[dict[str, Any]] = mapped_column(JSONB)  # not in the checksum
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (
        CheckConstraint(
            "no_start + not_applicable_other_value + not_applicable_not_recorded + met"
            " + breached_end_recorded + breached_end_not_recorded + open + undetermined_order"
            " + undetermined_attribute = cases",
            name="outcomes",
        ),
        CheckConstraint(
            "changed_applicable <= met + breached_end_recorded + breached_end_not_recorded"
            " + open + undetermined_order",
            name="changed_applicable",
        ),
        CheckConstraint(
            "changed_not_applicable <= not_applicable_other_value + not_applicable_not_recorded",
            name="changed_not_applicable",
        ),
        Index("ix_sla_result_dataset_created", "dataset_id", "created_at", "id"),
        Index("ix_sla_result_rule", "rule_id"),
    )


class SlaCase(Base):
    __tablename__ = "sla_case"

    result_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("sla_result.id", ondelete="CASCADE"), primary_key=True
    )
    case_id: Mapped[str] = mapped_column(Text(collation="C"), primary_key=True)
    verdict: Mapped[str] = mapped_column(String(16))
    detail: Mapped[str | None] = mapped_column(String(24))
    start_record: Mapped[int | None] = mapped_column(Integer)
    start_us: Mapped[int | None] = mapped_column(BigInteger)
    end_record: Mapped[int | None] = mapped_column(Integer)
    end_us: Mapped[int | None] = mapped_column(BigInteger)
    elapsed_us: Mapped[int | None] = mapped_column(BigInteger)
    last_record: Mapped[int | None] = mapped_column(Integer)
    end_at_start_instant: Mapped[bool] = mapped_column(Boolean)  # for every case with a start
    attribute_changed: Mapped[bool] = mapped_column(Boolean)

    __table_args__ = (
        CheckConstraint(
            "verdict IN ('met', 'breached', 'open', 'undetermined', 'not_applicable', 'no_start')",
            name="verdict",
        ),
        CheckConstraint(
            "CASE verdict"
            " WHEN 'breached' THEN coalesce(detail IN ('end_recorded', 'end_not_recorded'), false)"
            " WHEN 'undetermined' THEN coalesce(detail IN ('order', 'attribute'), false)"
            " WHEN 'not_applicable'"
            " THEN coalesce(detail IN ('other_value', 'attribute_not_recorded'), false)"
            " ELSE detail IS NULL END",
            name="detail",
        ),
        CheckConstraint(
            "(start_record IS NULL) = (verdict = 'no_start')"
            " AND (start_us IS NULL) = (verdict = 'no_start')",
            name="start",
        ),
        # A later end decided the verdict: a breach with one, and a met case unless a step of the
        # end activity shares the instant of the start (ADR-0049).
        CheckConstraint(
            "num_nulls(end_record, end_us, elapsed_us) IN (0, 3)"
            " AND (end_record IS NOT NULL) = (detail IS NOT DISTINCT FROM 'end_recorded'"
            " OR (verdict = 'met' AND NOT end_at_start_instant))",
            name="end",
        ),
        CheckConstraint(
            "(last_record IS NOT NULL) = (detail IS NOT DISTINCT FROM 'end_not_recorded')",
            name="last_record",
        ),
        CheckConstraint(
            "NOT (verdict = 'no_start' AND end_at_start_instant)", name="shared_instant"
        ),
        CheckConstraint(
            "NOT attribute_changed OR verdict IN ('met', 'breached', 'open', 'not_applicable')"
            " OR detail IS NOT DISTINCT FROM 'order'",
            name="attribute_changed",
        ),
        Index("ix_sla_case_verdict", "result_id", "verdict", "case_id"),
    )
