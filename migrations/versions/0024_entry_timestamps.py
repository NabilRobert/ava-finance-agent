"""When an entry was saved and last edited, shown beside its date.

Both columns start empty on the entries already kept: their save time is unknown, and
guessing would put a wrong time on them. saved_at's default is set after the column is
added, so it fills only new rows (a default given with ADD COLUMN would stamp every old
row with this moment). edited_at is set by Ava when an entry is changed
(`src/ava/entry_changes.py`). Written by hand.

Revision ID: 0024
Revises: 0023
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0024"
down_revision: str | None = "0023"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("ledger_entries", sa.Column("saved_at", sa.DateTime(timezone=True)))
    op.add_column("ledger_entries", sa.Column("edited_at", sa.DateTime(timezone=True)))
    op.alter_column("ledger_entries", "saved_at", server_default=sa.func.now())


def downgrade() -> None:
    op.drop_column("ledger_entries", "edited_at")
    op.drop_column("ledger_entries", "saved_at")
