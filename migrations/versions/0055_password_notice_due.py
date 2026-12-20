"""A password notice owed to a WhatsApp-only person (D92).

`users` gains `password_notice_due_at`. When a password is reset or changed, Telegram
people hear at once, with "Not me"; Yosan never writes first on WhatsApp, so for someone
whose only chat is WhatsApp the notice waits here, as the admin's fixes wait, and goes with
their next reply. None when nothing is owed.

Written by hand.

Revision ID: 0055
Revises: 0054
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0055"
down_revision: str | None = "0054"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "users", sa.Column("password_notice_due_at", sa.DateTime(timezone=True), nullable=True)
    )


def downgrade() -> None:
    op.drop_column("users", "password_notice_due_at")
