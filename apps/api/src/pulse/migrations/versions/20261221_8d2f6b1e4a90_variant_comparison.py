"""variant comparison

Migration 2 of 3 of the variant explorer (ADR-0040, ADR-0041):

* ``variant_comparison`` and ``variant_comparison_item``: one immutable result. Triggers refuse
  every UPDATE, through the function of migration 1; rows go only when their grouping is deleted
  with its dataset (cascade).

Additive only: two new tables and two triggers. Nothing that exists is altered or dropped, and
no data is moved. A foreign key to ``variant_grouping`` takes a short lock on that table while it
is created. ``downgrade`` drops exactly what this revision created; the function stays, since
migration 1 owns it.

Written by hand, as ``make migration`` cannot run in the sandbox of the agent that wrote it. The
drift test compares columns, keys and plain indexes with the models, not check constraints or
triggers: the integration tests of ``test_variants.py`` check those directly.

Revision ID: 8d2f6b1e4a90
Revises: c4e7a19d5b38
Create Date: 2026-12-21 15:00:00.000000+00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "8d2f6b1e4a90"
down_revision: str | None = "c4e7a19d5b38"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "variant_comparison",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("grouping_id", sa.Uuid(), nullable=False),
        sa.Column("cache_key", sa.String(length=64), nullable=False),
        sa.Column("checksum", sa.String(length=64), nullable=False),
        sa.Column("algorithm", sa.String(length=32), nullable=False),
        sa.Column("algorithm_version", sa.String(length=32), nullable=False),
        sa.Column("schema_version", sa.Integer(), nullable=False),
        sa.Column("filter_a", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("filter_b", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("max_steps", sa.BigInteger(), nullable=False),
        sa.Column("compared_steps", sa.BigInteger(), nullable=False),
        sa.Column("limit_reached", sa.Boolean(), nullable=False),
        sa.Column("totals", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("library_versions", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["grouping_id"],
            ["variant_grouping.id"],
            name=op.f("fk_variant_comparison_grouping_id_variant_grouping"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_variant_comparison")),
        sa.UniqueConstraint("cache_key", name=op.f("uq_variant_comparison_cache_key")),
    )
    op.create_index(
        "ix_variant_comparison_grouping_created",
        "variant_comparison",
        ["grouping_id", "created_at", "id"],
        unique=False,
    )
    op.create_table(
        "variant_comparison_item",
        sa.Column("comparison_id", sa.Uuid(), nullable=False),
        sa.Column("place", sa.Integer(), nullable=False),
        sa.Column("variant_number", sa.Integer(), nullable=False),
        sa.Column("change", sa.String(length=16), nullable=False),
        sa.Column("a_cases", sa.Integer(), nullable=False),
        sa.Column("b_cases", sa.Integer(), nullable=False),
        sa.Column("a_order_dependent", sa.Integer(), nullable=False),
        sa.Column("b_order_dependent", sa.Integer(), nullable=False),
        sa.Column("could_be", sa.Integer(), nullable=True),
        sa.Column("unsure", sa.Boolean(), nullable=False),
        sa.CheckConstraint(
            "change IN ('common', 'only_in_a', 'only_in_b', 'undetermined', 'not_checked')",
            name=op.f("ck_variant_comparison_item_change"),
        ),
        sa.CheckConstraint(
            "(could_be IS NOT NULL) = (change = 'undetermined')",
            name=op.f("ck_variant_comparison_item_could_be"),
        ),
        sa.CheckConstraint(
            "NOT unsure OR change = 'common'",
            name=op.f("ck_variant_comparison_item_unsure"),
        ),
        sa.ForeignKeyConstraint(
            ["comparison_id"],
            ["variant_comparison.id"],
            name=op.f("fk_variant_comparison_item_comparison_id_variant_comparison"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("comparison_id", "place", name=op.f("pk_variant_comparison_item")),
    )
    op.create_index(
        "uq_variant_comparison_item_variant",
        "variant_comparison_item",
        ["comparison_id", "variant_number"],
        unique=True,
    )
    # Triggers are not part of what Alembic compares: they are written out and tested.
    op.execute(
        """
        CREATE TRIGGER variant_comparison_immutable BEFORE UPDATE ON variant_comparison
            FOR EACH ROW EXECUTE FUNCTION pulse_reject_variant_update();
        CREATE TRIGGER variant_comparison_item_immutable BEFORE UPDATE ON variant_comparison_item
            FOR EACH ROW EXECUTE FUNCTION pulse_reject_variant_update();
        """
    )


def downgrade() -> None:
    op.execute(
        """
        DROP TRIGGER variant_comparison_item_immutable ON variant_comparison_item;
        DROP TRIGGER variant_comparison_immutable ON variant_comparison;
        """
    )
    op.drop_index("uq_variant_comparison_item_variant", table_name="variant_comparison_item")
    op.drop_table("variant_comparison_item")
    op.drop_index("ix_variant_comparison_grouping_created", table_name="variant_comparison")
    op.drop_table("variant_comparison")
