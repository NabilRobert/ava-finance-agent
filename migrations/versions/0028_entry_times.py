"""An entry's time beside its date, and a draft's changes waiting for the person's ✅.

`occurred_time` is the time of day the money moved, in the person's own time: written in
the message ("jam 19.30"), or the time the message came in. Entries and drafts already kept
have none, since guessing would put a wrong time on them; they show their date alone.

`changes` holds what the person changed on a draft (name, amount, category, date, time)
before saving it. The draft's own columns stay as Yosan read the message, so the grade of
the reading (D33) still sees what was read; the card shows the draft with its changes, and
✅ saves them. Written by hand.

Revision ID: 0028
Revises: 0027
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision: str = "0028"
down_revision: str | None = "0027"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("ledger_entries", sa.Column("occurred_time", sa.Time))
    op.add_column("entry_drafts", sa.Column("occurred_time", sa.Time))
    op.add_column("entry_drafts", sa.Column("changes", JSONB))


def downgrade() -> None:
    op.drop_column("entry_drafts", "changes")
    op.drop_column("entry_drafts", "occurred_time")
    op.drop_column("ledger_entries", "occurred_time")
