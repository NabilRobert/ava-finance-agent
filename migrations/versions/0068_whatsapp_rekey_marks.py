"""Two marks on WhatsApp rows still keyed by a number, for the startup re-key (bug 125).

- `lid_asked_at`: when WAHA last answered for the row's number without a LID it could move
  onto. The re-key asks such a row again only a day later, so a service restarting often
  doesn't ask WhatsApp's servers about the same numbers each time (ban risk).
- `flagged_at`: when the admin was told the row can't move, because its number's LID or
  phone is on another account. The admin is told once per row, and reconciles by hand.

Both stay null for a row keyed on its LID. `whatsapp_accounts` isn't read by the ingest and
has no row security, so new columns change nothing else.

Written by hand.

Revision ID: 0068
Revises: 0067
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0068"
down_revision: str | None = "0067"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "whatsapp_accounts", sa.Column("lid_asked_at", sa.DateTime(timezone=True), nullable=True)
    )
    op.add_column(
        "whatsapp_accounts", sa.Column("flagged_at", sa.DateTime(timezone=True), nullable=True)
    )


def downgrade() -> None:
    op.drop_column("whatsapp_accounts", "flagged_at")
    op.drop_column("whatsapp_accounts", "lid_asked_at")
