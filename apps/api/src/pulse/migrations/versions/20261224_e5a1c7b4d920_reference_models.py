"""reference models

Migration 1 of 2 of conformance checking (ADR-0044):

* ``reference_model``: one imported model, immutable. A trigger refuses every UPDATE, through one
  function for all tables of this phase. A row leaves only by the API's ``DELETE``.

Additive only: one table, one index, one function and one trigger. Nothing that exists is altered
or dropped, and no data is moved. ``downgrade`` drops exactly what this revision created.

Written by hand, as ``make migration`` cannot run in the sandbox of the agent that wrote it. The
drift test compares columns, keys and plain indexes with the models, not check constraints or
triggers: the integration tests of ``test_conformance_models.py`` check those directly.

Revision ID: e5a1c7b4d920
Revises: b7d3f9a2c6e1
Create Date: 2026-12-24 12:00:00.000000+00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "e5a1c7b4d920"
down_revision: str | None = "b7d3f9a2c6e1"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "reference_model",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("format_version", sa.Integer(), nullable=False),
        sa.Column("document", sa.Text(), nullable=False),
        sa.Column("checksum", sa.String(length=64), nullable=False),
        sa.Column("submitted_sha256", sa.String(length=64), nullable=False),
        sa.Column("blocks", sa.Integer(), nullable=False),
        sa.Column("activities", sa.Integer(), nullable=False),
        sa.Column("states", sa.Integer(), nullable=False),
        sa.Column("shortest_run", sa.Integer(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("format_version = 1", name=op.f("ck_reference_model_format_version")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_reference_model")),
        sa.UniqueConstraint("checksum", name=op.f("uq_reference_model_checksum")),
    )
    op.create_index(
        "ix_reference_model_created", "reference_model", ["created_at", "id"], unique=False
    )
    # Triggers are not part of what Alembic compares: they are written out and tested.
    op.execute(
        """
        CREATE FUNCTION pulse_reject_conformance_update() RETURNS trigger AS $$
        BEGIN
            RAISE EXCEPTION 'conformance rows are immutable' USING ERRCODE = 'restrict_violation';
        END;
        $$ LANGUAGE plpgsql;
        CREATE TRIGGER reference_model_immutable BEFORE UPDATE ON reference_model
            FOR EACH ROW EXECUTE FUNCTION pulse_reject_conformance_update();
        """
    )


def downgrade() -> None:
    op.execute(
        """
        DROP TRIGGER reference_model_immutable ON reference_model;
        DROP FUNCTION pulse_reject_conformance_update();
        """
    )
    op.drop_index("ix_reference_model_created", table_name="reference_model")
    op.drop_table("reference_model")
