"""variant clustering

Migration 3 of 3 of the variant explorer (ADR-0040, ADR-0042):

* ``variant_clustering`` and ``variant_cluster_member``: one immutable result. Triggers refuse
  every UPDATE, through the function of migration 1; rows go only when their grouping is deleted
  with its dataset (cascade).

Additive only: two new tables and two triggers. Nothing that exists is altered or dropped, and
no data is moved. A foreign key to ``variant_grouping`` takes a short lock on that table while it
is created. ``downgrade`` drops exactly what this revision created; the function stays, since
migration 1 owns it.

Written by hand, as ``make migration`` cannot run in the sandbox of the agent that wrote it. The
drift test compares columns, keys and plain indexes with the models, not check constraints or
triggers: the integration tests of ``test_variants.py`` check those directly.

Revision ID: b7d3f9a2c6e1
Revises: 8d2f6b1e4a90
Create Date: 2026-12-21 18:00:00.000000+00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "b7d3f9a2c6e1"
down_revision: str | None = "8d2f6b1e4a90"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "variant_clustering",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("grouping_id", sa.Uuid(), nullable=False),
        sa.Column("cache_key", sa.String(length=64), nullable=False),
        sa.Column("checksum", sa.String(length=64), nullable=False),
        sa.Column("algorithm", sa.String(length=32), nullable=False),
        sa.Column("algorithm_version", sa.String(length=32), nullable=False),
        sa.Column("schema_version", sa.Integer(), nullable=False),
        sa.Column("max_variants", sa.Integer(), nullable=False),
        sa.Column("max_steps", sa.Integer(), nullable=False),
        sa.Column("min_cases", sa.Integer(), nullable=False),
        sa.Column("unavailable", sa.String(length=32), nullable=True),
        sa.Column("scope", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("library_versions", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "unavailable IN ('too_few_variants', 'too_many_distinct')",
            name=op.f("ck_variant_clustering_unavailable"),
        ),
        sa.ForeignKeyConstraint(
            ["grouping_id"],
            ["variant_grouping.id"],
            name=op.f("fk_variant_clustering_grouping_id_variant_grouping"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_variant_clustering")),
        sa.UniqueConstraint("cache_key", name=op.f("uq_variant_clustering_cache_key")),
    )
    op.create_index(
        "ix_variant_clustering_grouping_created",
        "variant_clustering",
        ["grouping_id", "created_at", "id"],
        unique=False,
    )
    op.create_table(
        "variant_cluster_member",
        sa.Column("clustering_id", sa.Uuid(), nullable=False),
        sa.Column("max_edits", sa.SmallInteger(), nullable=False),
        sa.Column("variant_number", sa.Integer(), nullable=False),
        sa.Column("representative", sa.Integer(), nullable=False),
        sa.Column("distance", sa.SmallInteger(), nullable=False),
        sa.CheckConstraint(
            "max_edits BETWEEN 1 AND 3",
            name=op.f("ck_variant_cluster_member_max_edits"),
        ),
        sa.CheckConstraint(
            "distance BETWEEN 0 AND max_edits",
            name=op.f("ck_variant_cluster_member_distance"),
        ),
        sa.CheckConstraint(
            "(distance = 0) = (variant_number = representative)",
            name=op.f("ck_variant_cluster_member_itself"),
        ),
        sa.ForeignKeyConstraint(
            ["clustering_id"],
            ["variant_clustering.id"],
            name=op.f("fk_variant_cluster_member_clustering_id_variant_clustering"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint(
            "clustering_id",
            "max_edits",
            "variant_number",
            name=op.f("pk_variant_cluster_member"),
        ),
    )
    # Triggers are not part of what Alembic compares: they are written out and tested.
    op.execute(
        """
        CREATE TRIGGER variant_clustering_immutable BEFORE UPDATE ON variant_clustering
            FOR EACH ROW EXECUTE FUNCTION pulse_reject_variant_update();
        CREATE TRIGGER variant_cluster_member_immutable BEFORE UPDATE ON variant_cluster_member
            FOR EACH ROW EXECUTE FUNCTION pulse_reject_variant_update();
        """
    )


def downgrade() -> None:
    op.execute(
        """
        DROP TRIGGER variant_cluster_member_immutable ON variant_cluster_member;
        DROP TRIGGER variant_clustering_immutable ON variant_clustering;
        """
    )
    op.drop_table("variant_cluster_member")
    op.drop_index("ix_variant_clustering_grouping_created", table_name="variant_clustering")
    op.drop_table("variant_clustering")
