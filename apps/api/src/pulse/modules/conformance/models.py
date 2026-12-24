"""Persistence for conformance checking (ADR-0044, ADR-0046).

Migration 1 adds ``reference_model``: one imported model, which belongs to no dataset. A model is
immutable (no UPDATE, by trigger). It leaves only by the API's ``DELETE``, while nothing names it.

The canonical document is ``Text`` and not ``jsonb``, because ``jsonb`` does not keep the bytes
that the checksum is taken of.

Migration 2 adds the check of a dataset against a model:

* ``conformance_job``: one request, with the lease columns that ``pulse.leasing`` expects. At most
  one live (non-failed) job per cache key. It names its model without a foreign key, so that a
  failed job does not keep a model from being deleted; a deletion is refused while a live one does.
* ``conformance_result`` and its four tables: one immutable result (no UPDATE, by trigger),
  deleted only with its dataset, by cascade. It refers to its model with a foreign key that refuses
  the model's deletion.
  - ``conformance_activity``: the names behind the activity numbers, and their deviations;
  - ``conformance_form``: each distinct form, with its verdict and, if deviating, its alignment;
  - ``conformance_case``: the form of every case, with a copy of the form's verdict;
  - ``conformance_deviation``: each extra or missing step of each deviating case that was aligned.

Every total of a result is a column of it: nothing of a result is counted per request. Whole
numbers name activities and forms inside one result. Text that is sorted or compared has
collation ``"C"``, which is UTF-8 byte order.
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


class ReferenceModel(Base):
    __tablename__ = "reference_model"

    # uuid5 of the checksum: the same content always names the same model.
    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True)
    name: Mapped[str] = mapped_column(Text)  # a label, fixed by the first import
    format_version: Mapped[int] = mapped_column(Integer)
    document: Mapped[str] = mapped_column(Text)  # the canonical document, byte for byte
    checksum: Mapped[str] = mapped_column(String(64), unique=True)  # SHA-256 of ``document``
    submitted_sha256: Mapped[str] = mapped_column(String(64))  # of the first import's body
    blocks: Mapped[int] = mapped_column(Integer)
    activities: Mapped[int] = mapped_column(Integer)  # distinct names
    states: Mapped[int] = mapped_column(Integer)
    shortest_run: Mapped[int] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (
        CheckConstraint("format_version = 1", name="format_version"),
        Index("ix_reference_model_created", "created_at", "id"),
    )


class ConformanceStatus(StrEnum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"


class ConformanceJob(Base):
    __tablename__ = "conformance_job"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True)
    dataset_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("dataset.id", ondelete="CASCADE"))
    model_id: Mapped[uuid.UUID] = mapped_column(Uuid)  # not a foreign key (ADR-0046)
    model_checksum: Mapped[str] = mapped_column(String(64))  # what was requested
    status: Mapped[ConformanceStatus] = mapped_column(
        Enum(
            ConformanceStatus,
            name="conformance_status",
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
    # The normalised configuration of ADR-0046, the budgets included: what was requested.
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
        Index(
            "uq_conformance_job_live_cache_key",
            "cache_key",
            unique=True,
            postgresql_where=text("status <> 'failed'"),
        ),
        Index("ix_conformance_job_dataset_created", "dataset_id", "created_at"),
    )


class ConformanceResult(Base):
    __tablename__ = "conformance_result"

    # uuid5 of the cache key: the same inputs always name the same result.
    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True)
    dataset_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("dataset.id", ondelete="CASCADE"))
    model_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("reference_model.id", ondelete="RESTRICT")
    )
    cache_key: Mapped[str] = mapped_column(String(64), unique=True)
    dataset_fingerprint: Mapped[str] = mapped_column(String(64))
    model_checksum: Mapped[str] = mapped_column(String(64))
    checksum: Mapped[str] = mapped_column(String(64))  # SHA-256 of the canonical result
    algorithm: Mapped[str] = mapped_column(String(32))
    algorithm_version: Mapped[str] = mapped_column(String(32))
    schema_version: Mapped[int] = mapped_column(Integer)
    config: Mapped[dict[str, Any]] = mapped_column(JSONB)
    events: Mapped[int] = mapped_column(BigInteger)
    steps: Mapped[int] = mapped_column(BigInteger)
    other_events: Mapped[dict[str, Any]] = mapped_column(JSONB)  # by lifecycle value
    cases: Mapped[int] = mapped_column(Integer)
    cases_without_steps: Mapped[int] = mapped_column(Integer)
    cases_with_other_events: Mapped[int] = mapped_column(Integer)
    activities: Mapped[int] = mapped_column(Integer)
    activities_not_in_model: Mapped[int] = mapped_column(Integer)
    activities_not_in_log: Mapped[int] = mapped_column(Integer)
    forms: Mapped[int] = mapped_column(Integer)
    model_states: Mapped[int] = mapped_column(Integer)
    shortest_run: Mapped[int] = mapped_column(Integer)
    conforming: Mapped[int] = mapped_column(Integer)
    deviating: Mapped[int] = mapped_column(Integer)
    deviating_may_be_incomplete: Mapped[int] = mapped_column(Integer)
    undetermined_order: Mapped[int] = mapped_column(Integer)
    undetermined_limit_form: Mapped[int] = mapped_column(Integer)
    undetermined_limit_result: Mapped[int] = mapped_column(Integer)
    forms_conforming: Mapped[int] = mapped_column(Integer)
    forms_deviating: Mapped[int] = mapped_column(Integer)
    forms_deviating_may_be_incomplete: Mapped[int] = mapped_column(Integer)
    forms_undetermined_order: Mapped[int] = mapped_column(Integer)
    forms_undetermined_limit_form: Mapped[int] = mapped_column(Integer)
    forms_undetermined_limit_result: Mapped[int] = mapped_column(Integer)
    check_pairs_used: Mapped[int] = mapped_column(BigInteger)
    not_listed_form: Mapped[int] = mapped_column(Integer)
    not_listed_result: Mapped[int] = mapped_column(Integer)
    forms_not_listed_form: Mapped[int] = mapped_column(Integer)
    forms_not_listed_result: Mapped[int] = mapped_column(Integer)
    alignment_size_used: Mapped[int] = mapped_column(BigInteger)
    aligned_cases: Mapped[int] = mapped_column(Integer)
    alignment_cost: Mapped[int] = mapped_column(BigInteger)
    alignment_worst: Mapped[int] = mapped_column(BigInteger)
    library_versions: Mapped[dict[str, Any]] = mapped_column(JSONB)  # not in the checksum
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (
        CheckConstraint(
            "conforming + deviating + undetermined_order + undetermined_limit_form "
            "+ undetermined_limit_result + cases_without_steps = cases",
            name="verdicts",
        ),
        CheckConstraint("deviating_may_be_incomplete <= deviating", name="incomplete"),
        CheckConstraint("not_listed_form + not_listed_result <= deviating", name="not_listed"),
        CheckConstraint(
            "forms_conforming + forms_deviating + forms_undetermined_order "
            "+ forms_undetermined_limit_form + forms_undetermined_limit_result = forms",
            name="form_verdicts",
        ),
        CheckConstraint(
            "forms_deviating_may_be_incomplete <= forms_deviating", name="form_incomplete"
        ),
        CheckConstraint(
            "forms_not_listed_form + forms_not_listed_result <= forms_deviating",
            name="form_not_listed",
        ),
        CheckConstraint("alignment_cost <= alignment_worst", name="alignment_cost"),
        Index("ix_conformance_result_dataset_created", "dataset_id", "created_at", "id"),
        Index("ix_conformance_result_model", "model_id"),
    )


class ConformanceActivity(Base):
    __tablename__ = "conformance_activity"

    result_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("conformance_result.id", ondelete="CASCADE"), primary_key=True
    )
    number: Mapped[int] = mapped_column(Integer, primary_key=True)  # byte order, from 1
    activity: Mapped[str] = mapped_column(Text(collation="C"))
    in_model: Mapped[bool] = mapped_column(Boolean)
    steps: Mapped[int] = mapped_column(BigInteger)  # 0: only the model names it
    extra: Mapped[int] = mapped_column(BigInteger)
    missing: Mapped[int] = mapped_column(BigInteger)
    extra_cases: Mapped[int] = mapped_column(Integer)
    missing_cases: Mapped[int] = mapped_column(Integer)

    __table_args__ = (
        Index("uq_conformance_activity_activity", "result_id", "activity", unique=True),
    )


class ConformanceForm(Base):
    __tablename__ = "conformance_form"

    result_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("conformance_result.id", ondelete="CASCADE"), primary_key=True
    )
    number: Mapped[int] = mapped_column(Integer, primary_key=True)  # form order, from 1
    steps: Mapped[list[int]] = mapped_column(ARRAY(Integer))
    instants: Mapped[list[int]] = mapped_column(ARRAY(Integer))
    step_count: Mapped[int] = mapped_column(Integer)
    cases: Mapped[int] = mapped_column(Integer)
    order_dependent: Mapped[bool] = mapped_column(Boolean)
    verdict: Mapped[str] = mapped_column(String(16))
    reason: Mapped[str | None] = mapped_column(String(8))
    limit_scope: Mapped[str | None] = mapped_column(String(8))
    may_be_incomplete: Mapped[bool | None] = mapped_column(Boolean)
    pairs: Mapped[int | None] = mapped_column(BigInteger)
    cost: Mapped[int | None] = mapped_column(Integer)
    move_kinds: Mapped[list[int] | None] = mapped_column(ARRAY(SmallInteger))
    move_activities: Mapped[list[int] | None] = mapped_column(ARRAY(Integer))
    not_listed: Mapped[str | None] = mapped_column(String(8))

    __table_args__ = (
        CheckConstraint("verdict IN ('conforming', 'deviating', 'undetermined')", name="verdict"),
        CheckConstraint("reason IN ('order', 'limit')", name="reason"),
        CheckConstraint("limit_scope IN ('form', 'result')", name="limit_scope"),
        CheckConstraint("not_listed IN ('form', 'result')", name="not_listed"),
        CheckConstraint("(reason IS NOT NULL) = (verdict = 'undetermined')", name="reason_set"),
        CheckConstraint(
            "(limit_scope IS NOT NULL) = (reason IS NOT DISTINCT FROM 'limit')",
            name="limit_scope_set",
        ),
        CheckConstraint(
            "(may_be_incomplete IS NOT NULL) = (verdict = 'deviating')", name="mark_set"
        ),
        CheckConstraint(
            "(pairs IS NOT NULL) = (order_dependent AND reason IS DISTINCT FROM 'limit')",
            name="pairs_set",
        ),
        CheckConstraint(
            "cost IS NULL OR (verdict = 'deviating' AND cost >= 1)", name="cost_of_deviating"
        ),
        CheckConstraint("(move_kinds IS NOT NULL) = (cost IS NOT NULL)", name="move_kinds_set"),
        CheckConstraint(
            "(move_activities IS NOT NULL) = (cost IS NOT NULL)", name="move_activities_set"
        ),
        CheckConstraint("cardinality(move_kinds) = cardinality(move_activities)", name="moves"),
        CheckConstraint(
            "(not_listed IS NOT NULL) = (verdict = 'deviating' AND cost IS NULL)",
            name="not_listed_set",
        ),
    )


class ConformanceCase(Base):
    __tablename__ = "conformance_case"

    result_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("conformance_result.id", ondelete="CASCADE"), primary_key=True
    )
    case_id: Mapped[str] = mapped_column(Text(collation="C"), primary_key=True)
    form_number: Mapped[int | None] = mapped_column(Integer)  # null: the case has no step
    verdict: Mapped[str | None] = mapped_column(String(16))  # a copy of the form's
    reason: Mapped[str | None] = mapped_column(String(8))
    limit_scope: Mapped[str | None] = mapped_column(String(8))
    may_be_incomplete: Mapped[bool | None] = mapped_column(Boolean)
    other_events: Mapped[int] = mapped_column(Integer)

    __table_args__ = (
        ForeignKeyConstraint(
            ["result_id", "form_number"],
            ["conformance_form.result_id", "conformance_form.number"],
            ondelete="CASCADE",
        ),
        CheckConstraint("(verdict IS NULL) = (form_number IS NULL)", name="verdict_set"),
        Index("ix_conformance_case_form", "result_id", "form_number", "case_id"),
        Index("ix_conformance_case_verdict", "result_id", "verdict", "case_id"),
    )


class ConformanceDeviation(Base):
    __tablename__ = "conformance_deviation"

    result_id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True)
    case_id: Mapped[str] = mapped_column(Text(collation="C"), primary_key=True)
    place: Mapped[int] = mapped_column(Integer, primary_key=True)  # among all moves, from 1
    kind: Mapped[str] = mapped_column(String(8))
    activity_number: Mapped[int] = mapped_column(Integer)  # no foreign key (ADR-0046)
    event: Mapped[int | None] = mapped_column(Integer)  # source position of an extra step
    before_event: Mapped[int | None] = mapped_column(Integer)
    after_event: Mapped[int | None] = mapped_column(Integer)

    __table_args__ = (
        ForeignKeyConstraint(
            ["result_id", "case_id"],
            ["conformance_case.result_id", "conformance_case.case_id"],
            ondelete="CASCADE",
        ),
        CheckConstraint("kind IN ('extra', 'missing')", name="kind"),
        CheckConstraint("(event IS NOT NULL) = (kind = 'extra')", name="event_set"),
        Index(
            "ix_conformance_deviation_activity",
            "result_id",
            "activity_number",
            "kind",
            "case_id",
            "place",
        ),
    )
