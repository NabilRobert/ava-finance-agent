"""A return waits for the person's next WhatsApp reply (D146).

`payment_requests.whatsapp_return_due_at` is the mark of money sent back that WhatsApp hasn't
told yet. It is apart from `whatsapp_notice_due_at`, so an undo and a return can both wait.

The downgrade drops the column.

Written by hand.

Revision ID: 0084
Revises: 0083
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0084"
down_revision: str | None = "0083"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "payment_requests",
        sa.Column("whatsapp_return_due_at", sa.DateTime(timezone=True), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("payment_requests", "whatsapp_return_due_at")
