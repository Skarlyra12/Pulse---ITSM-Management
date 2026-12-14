"""baseline

Starts the migration history. Phase 00 defines no domain tables, so this revision only
gives every later migration a common root and lets readiness checks confirm the schema
is at the expected head. The first domain tables arrive with Event Log Management.

Revision ID: 933697ab63fd
Revises:
Create Date: 2026-12-14 02:39:52.876752+00:00
"""

from collections.abc import Sequence

revision: str = "933697ab63fd"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
