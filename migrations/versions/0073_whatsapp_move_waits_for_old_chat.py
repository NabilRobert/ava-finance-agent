"""A new WhatsApp waits for the old one's say-so before it takes an account over (bug 138).

Someone with no Telegram hears every notice on WhatsApp, and answers it there. A web session
alone could make a connect code, send it from another phone, and that phone took the
account's place, so the owner's chat stopped hearing of the intruder. Now, when such an
account already has a WhatsApp, the new chat's "YA" only holds the move:
`whatsapp_connect_codes` gains `move_held_at`, set at that "YA", and the move finishes when
the chat connected now sends the same code (ava/whatsapp/move.py). Null: no move is waiting.

The downgrade drops the column, a waiting move included: the code before this one moves at
the "YA" and never reads it, and a code lives five minutes.

Written by hand.

Revision ID: 0073
Revises: 0072
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0073"
down_revision: str | None = "0072"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "whatsapp_connect_codes",
        sa.Column("move_held_at", sa.DateTime(timezone=True), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("whatsapp_connect_codes", "move_held_at")
