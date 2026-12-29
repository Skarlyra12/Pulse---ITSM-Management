"""conformance results

Migration 2 of 2 of conformance checking (ADR-0046):

* ``conformance_job``: one request for a check, with the lease columns of ``pulse.leasing``. At most
  one live (non-failed) job per cache key. It is mutable.
* ``conformance_result``, ``conformance_activity``, ``conformance_form``, ``conformance_case`` and
  ``conformance_deviation``: one immutable result. A trigger refuses every UPDATE, through the
  function of migration 1. Everything hangs from the dataset by ``ON DELETE CASCADE``; the result
  refers to its model with ``RESTRICT``.

Additive only: six tables with their indexes, and five triggers that use the function of migration
1. Nothing that exists is altered or dropped, and no data is moved. ``downgrade`` drops exactly what
this revision created.

Written by hand, as ``make migration`` cannot run in the sandbox of the agent that wrote it. The
drift test compares columns, keys and plain indexes with the models, not check constraints, the
condition of a partial index or triggers: the integration tests of ``test_conformance.py`` check
those directly.

Revision ID: a3d8f1c6b2e9
Revises: e5a1c7b4d920
Create Date: 2026-12-24 18:00:00.000000+00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "a3d8f1c6b2e9"
down_revision: str | None = "e5a1c7b4d920"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

RESULT_TABLES = (
    "conformance_result",
    "conformance_activity",
    "conformance_form",
    "conformance_case",
    "conformance_deviation",
)


def _now() -> sa.Column[object]:
    return sa.Column(
        "created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
    )


def _jsonb(name: str, *, nullable: bool = False) -> sa.Column[object]:
    return sa.Column(name, postgresql.JSONB(astext_type=sa.Text()), nullable=nullable)


def upgrade() -> None:
    op.create_table(
        "conformance_job",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("dataset_id", sa.Uuid(), nullable=False),
        sa.Column("model_id", sa.Uuid(), nullable=False),
        sa.Column("model_checksum", sa.String(length=64), nullable=False),
        sa.Column(
            "status",
            sa.Enum(
                "pending",
                "running",
                "completed",
                "failed",
                name="conformance_status",
                native_enum=False,
                create_constraint=False,
                length=16,
            ),
            nullable=False,
        ),
        sa.Column("cache_key", sa.String(length=64), nullable=False),
        sa.Column("dataset_fingerprint", sa.String(length=64), nullable=False),
        sa.Column("algorithm", sa.String(length=32), nullable=False),
        sa.Column("algorithm_version", sa.String(length=32), nullable=False),
        _jsonb("config"),
        sa.Column("attempts", sa.Integer(), nullable=False),
        sa.Column("lease_owner", sa.String(length=128), nullable=True),
        sa.Column("lease_expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("error_code", sa.String(length=64), nullable=True),
        sa.Column("error_detail", sa.Text(), nullable=True),
        _jsonb("timings", nullable=True),
        _now(),
        sa.Column("enqueued_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "status IN ('pending', 'running', 'completed', 'failed')",
            name=op.f("ck_conformance_job_conformance_status"),
        ),
        sa.ForeignKeyConstraint(
            ["dataset_id"],
            ["dataset.id"],
            name=op.f("fk_conformance_job_dataset_id_dataset"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_conformance_job")),
    )
    op.create_index(
        "uq_conformance_job_live_cache_key",
        "conformance_job",
        ["cache_key"],
        unique=True,
        postgresql_where=sa.text("status <> 'failed'"),
    )
    op.create_index(
        "ix_conformance_job_dataset_created", "conformance_job", ["dataset_id", "created_at"]
    )

    op.create_table(
        "conformance_result",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("dataset_id", sa.Uuid(), nullable=False),
        sa.Column("model_id", sa.Uuid(), nullable=False),
        sa.Column("cache_key", sa.String(length=64), nullable=False),
        sa.Column("dataset_fingerprint", sa.String(length=64), nullable=False),
        sa.Column("model_checksum", sa.String(length=64), nullable=False),
        sa.Column("checksum", sa.String(length=64), nullable=False),
        sa.Column("algorithm", sa.String(length=32), nullable=False),
        sa.Column("algorithm_version", sa.String(length=32), nullable=False),
        sa.Column("schema_version", sa.Integer(), nullable=False),
        _jsonb("config"),
        sa.Column("events", sa.BigInteger(), nullable=False),
        sa.Column("steps", sa.BigInteger(), nullable=False),
        _jsonb("other_events"),
        *(
            sa.Column(name, sa.Integer(), nullable=False)
            for name in (
                "cases",
                "cases_without_steps",
                "cases_with_other_events",
                "activities",
                "activities_not_in_model",
                "activities_not_in_log",
                "forms",
                "model_states",
                "shortest_run",
                "conforming",
                "deviating",
                "deviating_may_be_incomplete",
                "undetermined_order",
                "undetermined_limit_form",
                "undetermined_limit_result",
                "forms_conforming",
                "forms_deviating",
                "forms_deviating_may_be_incomplete",
                "forms_undetermined_order",
                "forms_undetermined_limit_form",
                "forms_undetermined_limit_result",
            )
        ),
        sa.Column("check_pairs_used", sa.BigInteger(), nullable=False),
        *(
            sa.Column(name, sa.Integer(), nullable=False)
            for name in (
                "not_listed_form",
                "not_listed_result",
                "forms_not_listed_form",
                "forms_not_listed_result",
            )
        ),
        sa.Column("alignment_size_used", sa.BigInteger(), nullable=False),
        sa.Column("aligned_cases", sa.Integer(), nullable=False),
        sa.Column("alignment_cost", sa.BigInteger(), nullable=False),
        sa.Column("alignment_worst", sa.BigInteger(), nullable=False),
        _jsonb("library_versions"),
        _now(),
        sa.CheckConstraint(
            "conforming + deviating + undetermined_order + undetermined_limit_form "
            "+ undetermined_limit_result + cases_without_steps = cases",
            name=op.f("ck_conformance_result_verdicts"),
        ),
        sa.CheckConstraint(
            "deviating_may_be_incomplete <= deviating",
            name=op.f("ck_conformance_result_incomplete"),
        ),
        sa.CheckConstraint(
            "not_listed_form + not_listed_result <= deviating",
            name=op.f("ck_conformance_result_not_listed"),
        ),
        sa.CheckConstraint(
            "forms_conforming + forms_deviating + forms_undetermined_order "
            "+ forms_undetermined_limit_form + forms_undetermined_limit_result = forms",
            name=op.f("ck_conformance_result_form_verdicts"),
        ),
        sa.CheckConstraint(
            "forms_deviating_may_be_incomplete <= forms_deviating",
            name=op.f("ck_conformance_result_form_incomplete"),
        ),
        sa.CheckConstraint(
            "forms_not_listed_form + forms_not_listed_result <= forms_deviating",
            name=op.f("ck_conformance_result_form_not_listed"),
        ),
        sa.CheckConstraint(
            "alignment_cost <= alignment_worst",
            name=op.f("ck_conformance_result_alignment_cost"),
        ),
        sa.ForeignKeyConstraint(
            ["dataset_id"],
            ["dataset.id"],
            name=op.f("fk_conformance_result_dataset_id_dataset"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["model_id"],
            ["reference_model.id"],
            name=op.f("fk_conformance_result_model_id_reference_model"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_conformance_result")),
        sa.UniqueConstraint("cache_key", name=op.f("uq_conformance_result_cache_key")),
    )
    op.create_index(
        "ix_conformance_result_dataset_created",
        "conformance_result",
        ["dataset_id", "created_at", "id"],
    )
    op.create_index("ix_conformance_result_model", "conformance_result", ["model_id"])

    op.create_table(
        "conformance_activity",
        sa.Column("result_id", sa.Uuid(), nullable=False),
        sa.Column("number", sa.Integer(), nullable=False),
        sa.Column("activity", sa.Text(collation="C"), nullable=False),
        sa.Column("in_model", sa.Boolean(), nullable=False),
        sa.Column("steps", sa.BigInteger(), nullable=False),
        sa.Column("extra", sa.BigInteger(), nullable=False),
        sa.Column("missing", sa.BigInteger(), nullable=False),
        sa.Column("extra_cases", sa.Integer(), nullable=False),
        sa.Column("missing_cases", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(
            ["result_id"],
            ["conformance_result.id"],
            name=op.f("fk_conformance_activity_result_id_conformance_result"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("result_id", "number", name=op.f("pk_conformance_activity")),
    )
    op.create_index(
        "uq_conformance_activity_activity",
        "conformance_activity",
        ["result_id", "activity"],
        unique=True,
    )

    op.create_table(
        "conformance_form",
        sa.Column("result_id", sa.Uuid(), nullable=False),
        sa.Column("number", sa.Integer(), nullable=False),
        sa.Column("steps", postgresql.ARRAY(sa.Integer()), nullable=False),
        sa.Column("instants", postgresql.ARRAY(sa.Integer()), nullable=False),
        sa.Column("step_count", sa.Integer(), nullable=False),
        sa.Column("cases", sa.Integer(), nullable=False),
        sa.Column("order_dependent", sa.Boolean(), nullable=False),
        sa.Column("verdict", sa.String(length=16), nullable=False),
        sa.Column("reason", sa.String(length=8), nullable=True),
        sa.Column("limit_scope", sa.String(length=8), nullable=True),
        sa.Column("may_be_incomplete", sa.Boolean(), nullable=True),
        sa.Column("pairs", sa.BigInteger(), nullable=True),
        sa.Column("cost", sa.Integer(), nullable=True),
        sa.Column("move_kinds", postgresql.ARRAY(sa.SmallInteger()), nullable=True),
        sa.Column("move_activities", postgresql.ARRAY(sa.Integer()), nullable=True),
        sa.Column("not_listed", sa.String(length=8), nullable=True),
        sa.CheckConstraint(
            "verdict IN ('conforming', 'deviating', 'undetermined')",
            name=op.f("ck_conformance_form_verdict"),
        ),
        sa.CheckConstraint("reason IN ('order', 'limit')", name=op.f("ck_conformance_form_reason")),
        sa.CheckConstraint(
            "limit_scope IN ('form', 'result')", name=op.f("ck_conformance_form_limit_scope")
        ),
        sa.CheckConstraint(
            "not_listed IN ('form', 'result')", name=op.f("ck_conformance_form_not_listed")
        ),
        sa.CheckConstraint(
            "(reason IS NOT NULL) = (verdict = 'undetermined')",
            name=op.f("ck_conformance_form_reason_set"),
        ),
        sa.CheckConstraint(
            "(limit_scope IS NOT NULL) = (reason IS NOT DISTINCT FROM 'limit')",
            name=op.f("ck_conformance_form_limit_scope_set"),
        ),
        sa.CheckConstraint(
            "(may_be_incomplete IS NOT NULL) = (verdict = 'deviating')",
            name=op.f("ck_conformance_form_mark_set"),
        ),
        sa.CheckConstraint(
            "(pairs IS NOT NULL) = (order_dependent AND reason IS DISTINCT FROM 'limit')",
            name=op.f("ck_conformance_form_pairs_set"),
        ),
        sa.CheckConstraint(
            "cost IS NULL OR (verdict = 'deviating' AND cost >= 1)",
            name=op.f("ck_conformance_form_cost_of_deviating"),
        ),
        sa.CheckConstraint(
            "(move_kinds IS NOT NULL) = (cost IS NOT NULL)",
            name=op.f("ck_conformance_form_move_kinds_set"),
        ),
        sa.CheckConstraint(
            "(move_activities IS NOT NULL) = (cost IS NOT NULL)",
            name=op.f("ck_conformance_form_move_activities_set"),
        ),
        sa.CheckConstraint(
            "cardinality(move_kinds) = cardinality(move_activities)",
            name=op.f("ck_conformance_form_moves"),
        ),
        sa.CheckConstraint(
            "(not_listed IS NOT NULL) = (verdict = 'deviating' AND cost IS NULL)",
            name=op.f("ck_conformance_form_not_listed_set"),
        ),
        sa.ForeignKeyConstraint(
            ["result_id"],
            ["conformance_result.id"],
            name=op.f("fk_conformance_form_result_id_conformance_result"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("result_id", "number", name=op.f("pk_conformance_form")),
    )

    op.create_table(
        "conformance_case",
        sa.Column("result_id", sa.Uuid(), nullable=False),
        sa.Column("case_id", sa.Text(collation="C"), nullable=False),
        sa.Column("form_number", sa.Integer(), nullable=True),
        sa.Column("verdict", sa.String(length=16), nullable=True),
        sa.Column("reason", sa.String(length=8), nullable=True),
        sa.Column("limit_scope", sa.String(length=8), nullable=True),
        sa.Column("may_be_incomplete", sa.Boolean(), nullable=True),
        sa.Column("other_events", sa.Integer(), nullable=False),
        sa.CheckConstraint(
            "(verdict IS NULL) = (form_number IS NULL)",
            name=op.f("ck_conformance_case_verdict_set"),
        ),
        sa.ForeignKeyConstraint(
            ["result_id"],
            ["conformance_result.id"],
            name=op.f("fk_conformance_case_result_id_conformance_result"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["result_id", "form_number"],
            ["conformance_form.result_id", "conformance_form.number"],
            name=op.f("fk_conformance_case_result_id_conformance_form"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("result_id", "case_id", name=op.f("pk_conformance_case")),
    )
    op.create_index(
        "ix_conformance_case_form", "conformance_case", ["result_id", "form_number", "case_id"]
    )
    op.create_index(
        "ix_conformance_case_verdict", "conformance_case", ["result_id", "verdict", "case_id"]
    )

    op.create_table(
        "conformance_deviation",
        sa.Column("result_id", sa.Uuid(), nullable=False),
        sa.Column("case_id", sa.Text(collation="C"), nullable=False),
        sa.Column("place", sa.Integer(), nullable=False),
        sa.Column("kind", sa.String(length=8), nullable=False),
        sa.Column("activity_number", sa.Integer(), nullable=False),
        sa.Column("event", sa.Integer(), nullable=True),
        sa.Column("before_event", sa.Integer(), nullable=True),
        sa.Column("after_event", sa.Integer(), nullable=True),
        sa.CheckConstraint(
            "kind IN ('extra', 'missing')", name=op.f("ck_conformance_deviation_kind")
        ),
        sa.CheckConstraint(
            "(event IS NOT NULL) = (kind = 'extra')",
            name=op.f("ck_conformance_deviation_event_set"),
        ),
        sa.ForeignKeyConstraint(
            ["result_id", "case_id"],
            ["conformance_case.result_id", "conformance_case.case_id"],
            name=op.f("fk_conformance_deviation_result_id_conformance_case"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint(
            "result_id", "case_id", "place", name=op.f("pk_conformance_deviation")
        ),
    )
    op.create_index(
        "ix_conformance_deviation_activity",
        "conformance_deviation",
        ["result_id", "activity_number", "kind", "case_id", "place"],
    )

    # Triggers are not part of what Alembic compares: they are written out and tested.
    for table in RESULT_TABLES:
        op.execute(
            f"CREATE TRIGGER {table}_immutable BEFORE UPDATE ON {table} "
            "FOR EACH ROW EXECUTE FUNCTION pulse_reject_conformance_update()"
        )


def downgrade() -> None:
    for table in reversed(RESULT_TABLES):
        op.execute(f"DROP TRIGGER {table}_immutable ON {table}")
    op.drop_table("conformance_deviation")
    op.drop_table("conformance_case")
    op.drop_table("conformance_form")
    op.drop_table("conformance_activity")
    op.drop_table("conformance_result")
    op.drop_table("conformance_job")
