"""The daily summary (D42): whether a person gets it, at what time, and their language.

`summary_enabled` and `summary_time` are the person's own choice on the Account page;
everyone starts on, at 00:01. `summary_sent_for` is the day the last summary covered, so
a summary goes once even though the bot asks every minute. `language` is Telegram's
language for the person, kept from their last message, so a summary sent at night is in
the words they read. Written by hand.

Revision ID: 0025
Revises: 0024
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0025"
down_revision: str | None = "0024"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("users", sa.Column("language", sa.String(2)))
    op.add_column(
        "users",
        sa.Column("summary_enabled", sa.Boolean, nullable=False, server_default=sa.true()),
    )
    op.add_column(
        "users",
        sa.Column("summary_time", sa.Time, nullable=False, server_default=sa.text("'00:01'")),
    )
    op.add_column("users", sa.Column("summary_sent_for", sa.Date))


def downgrade() -> None:
    op.drop_column("users", "summary_sent_for")
    op.drop_column("users", "summary_time")
    op.drop_column("users", "summary_enabled")
    op.drop_column("users", "language")
