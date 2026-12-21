"""variant grouping

Migration 1 of 3 of the variant explorer (ADR-0040):

* ``variant_job``: requests for a computation of any kind, leased like analytics jobs
  (ADR-0030). The partial unique index on ``cache_key`` allows one live (non-failed) job per
  cache key.
* ``variant_grouping``, ``variant_activity``, ``variant`` and ``variant_case``: one immutable
  result. Triggers refuse every UPDATE; rows go only when their dataset is deleted (cascade).

Additive only: five new tables, one function and four triggers. Nothing that exists is altered
or dropped, and no data is moved. A foreign key to ``dataset`` takes a short lock on that table
while it is created. ``downgrade`` drops exactly what this revision created.

Written by hand after the analytics migration, as ``make migration`` cannot run in the sandbox
of the agent that wrote it. The drift test compares columns, keys and plain indexes with the
models, not check constraints, the condition of a partial index or triggers: the integration
tests of ``test_variants.py`` check those directly.

Revision ID: c4e7a19d5b38
Revises: aea8ee9ab06e
Create Date: 2026-12-21 12:00:00.000000+00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "c4e7a19d5b38"
down_revision: str | None = "aea8ee9ab06e"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "variant_grouping",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("dataset_id", sa.Uuid(), nullable=False),
        sa.Column("cache_key", sa.String(length=64), nullable=False),
        sa.Column("dataset_fingerprint", sa.String(length=64), nullable=False),
        sa.Column("checksum", sa.String(length=64), nullable=False),
        sa.Column("algorithm", sa.String(length=32), nullable=False),
        sa.Column("algorithm_version", sa.String(length=32), nullable=False),
        sa.Column("schema_version", sa.Integer(), nullable=False),
        sa.Column("config", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("events", sa.BigInteger(), nullable=False),
        sa.Column("steps", sa.BigInteger(), nullable=False),
        sa.Column("other_events", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("cases", sa.Integer(), nullable=False),
        sa.Column("cases_with_steps", sa.Integer(), nullable=False),
        sa.Column("cases_with_other_events", sa.Integer(), nullable=False),
        sa.Column("order_dependent_cases", sa.Integer(), nullable=False),
        sa.Column("variants", sa.Integer(), nullable=False),
        sa.Column("activities", sa.Integer(), nullable=False),
        sa.Column("library_versions", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["dataset_id"],
            ["dataset.id"],
            name=op.f("fk_variant_grouping_dataset_id_dataset"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_variant_grouping")),
        sa.UniqueConstraint("cache_key", name=op.f("uq_variant_grouping_cache_key")),
    )
    op.create_index(
        "ix_variant_grouping_dataset_created",
        "variant_grouping",
        ["dataset_id", "created_at", "id"],
        unique=False,
    )
    op.create_table(
        "variant_activity",
        sa.Column("grouping_id", sa.Uuid(), nullable=False),
        sa.Column("number", sa.Integer(), nullable=False),
        sa.Column("activity", sa.Text(collation="C"), nullable=False),
        sa.Column("steps", sa.BigInteger(), nullable=False),
        sa.Column("other_events", sa.BigInteger(), nullable=False),
        sa.ForeignKeyConstraint(
            ["grouping_id"],
            ["variant_grouping.id"],
            name=op.f("fk_variant_activity_grouping_id_variant_grouping"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("grouping_id", "number", name=op.f("pk_variant_activity")),
    )
    op.create_index(
        "uq_variant_activity_activity",
        "variant_activity",
        ["grouping_id", "activity"],
        unique=True,
    )
    op.create_table(
        "variant",
        sa.Column("grouping_id", sa.Uuid(), nullable=False),
        sa.Column("number", sa.Integer(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("rank", sa.Integer(), nullable=False),
        sa.Column("tied", sa.Boolean(), nullable=False),
        sa.Column("cases", sa.Integer(), nullable=False),
        sa.Column("order_dependent_cases", sa.Integer(), nullable=False),
        sa.Column("step_count", sa.Integer(), nullable=False),
        sa.Column("first_activity", sa.Integer(), nullable=False),
        sa.Column("last_activity", sa.Integer(), nullable=False),
        sa.Column("steps", postgresql.ARRAY(sa.Integer()), nullable=False),
        sa.ForeignKeyConstraint(
            ["grouping_id"],
            ["variant_grouping.id"],
            name=op.f("fk_variant_grouping_id_variant_grouping"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("grouping_id", "number", name=op.f("pk_variant")),
    )
    op.create_index("uq_variant_position", "variant", ["grouping_id", "position"], unique=True)
    op.create_table(
        "variant_case",
        sa.Column("grouping_id", sa.Uuid(), nullable=False),
        sa.Column("case_id", sa.Text(collation="C"), nullable=False),
        sa.Column("variant_number", sa.Integer(), nullable=True),
        sa.Column("started_us", sa.BigInteger(), nullable=False),
        sa.Column("ended_us", sa.BigInteger(), nullable=False),
        sa.Column("other_events", sa.Integer(), nullable=False),
        sa.Column("instants", postgresql.ARRAY(sa.Integer()), nullable=True),
        sa.ForeignKeyConstraint(
            ["grouping_id", "variant_number"],
            ["variant.grouping_id", "variant.number"],
            name=op.f("fk_variant_case_grouping_id_variant"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["grouping_id"],
            ["variant_grouping.id"],
            name=op.f("fk_variant_case_grouping_id_variant_grouping"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("grouping_id", "case_id", name=op.f("pk_variant_case")),
    )
    op.create_index(
        "ix_variant_case_variant",
        "variant_case",
        ["grouping_id", "variant_number", "case_id"],
        unique=False,
    )
    op.create_table(
        "variant_job",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("dataset_id", sa.Uuid(), nullable=False),
        sa.Column(
            "kind",
            sa.Enum(
                "grouping",
                "comparison",
                "clustering",
                name="variant_kind",
                native_enum=False,
                create_constraint=True,
                length=16,
            ),
            nullable=False,
        ),
        sa.Column("grouping_id", sa.Uuid(), nullable=True),
        sa.Column(
            "status",
            sa.Enum(
                "pending",
                "running",
                "completed",
                "failed",
                name="variant_status",
                native_enum=False,
                create_constraint=True,
                length=16,
            ),
            nullable=False,
        ),
        sa.Column("cache_key", sa.String(length=64), nullable=False),
        sa.Column("dataset_fingerprint", sa.String(length=64), nullable=False),
        sa.Column("algorithm", sa.String(length=32), nullable=False),
        sa.Column("algorithm_version", sa.String(length=32), nullable=False),
        sa.Column("config", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("attempts", sa.Integer(), nullable=False),
        sa.Column("lease_owner", sa.String(length=128), nullable=True),
        sa.Column("lease_expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("error_code", sa.String(length=64), nullable=True),
        sa.Column("error_detail", sa.Text(), nullable=True),
        sa.Column("timings", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("enqueued_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(
            ["dataset_id"],
            ["dataset.id"],
            name=op.f("fk_variant_job_dataset_id_dataset"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_variant_job")),
    )
    op.create_index(
        "ix_variant_job_dataset_created",
        "variant_job",
        ["dataset_id", "created_at"],
        unique=False,
    )
    op.create_index(
        "uq_variant_job_live_cache_key",
        "variant_job",
        ["cache_key"],
        unique=True,
        postgresql_where=sa.text("status <> 'failed'"),
    )
    # Triggers are not part of what Alembic compares: they are written out and tested.
    op.execute(
        """
        CREATE FUNCTION pulse_reject_variant_update() RETURNS trigger AS $$
        BEGIN
            RAISE EXCEPTION 'variant results are immutable' USING ERRCODE = 'restrict_violation';
        END;
        $$ LANGUAGE plpgsql;
        CREATE TRIGGER variant_grouping_immutable BEFORE UPDATE ON variant_grouping
            FOR EACH ROW EXECUTE FUNCTION pulse_reject_variant_update();
        CREATE TRIGGER variant_activity_immutable BEFORE UPDATE ON variant_activity
            FOR EACH ROW EXECUTE FUNCTION pulse_reject_variant_update();
        CREATE TRIGGER variant_immutable BEFORE UPDATE ON variant
            FOR EACH ROW EXECUTE FUNCTION pulse_reject_variant_update();
        CREATE TRIGGER variant_case_immutable BEFORE UPDATE ON variant_case
            FOR EACH ROW EXECUTE FUNCTION pulse_reject_variant_update();
        """
    )


def downgrade() -> None:
    op.execute(
        """
        DROP TRIGGER variant_case_immutable ON variant_case;
        DROP TRIGGER variant_immutable ON variant;
        DROP TRIGGER variant_activity_immutable ON variant_activity;
        DROP TRIGGER variant_grouping_immutable ON variant_grouping;
        DROP FUNCTION pulse_reject_variant_update();
        """
    )
    op.drop_index(
        "uq_variant_job_live_cache_key",
        table_name="variant_job",
        postgresql_where=sa.text("status <> 'failed'"),
    )
    op.drop_index("ix_variant_job_dataset_created", table_name="variant_job")
    op.drop_table("variant_job")
    op.drop_index("ix_variant_case_variant", table_name="variant_case")
    op.drop_table("variant_case")
    op.drop_index("uq_variant_position", table_name="variant")
    op.drop_table("variant")
    op.drop_index("uq_variant_activity_activity", table_name="variant_activity")
    op.drop_table("variant_activity")
    op.drop_index("ix_variant_grouping_dataset_created", table_name="variant_grouping")
    op.drop_table("variant_grouping")
