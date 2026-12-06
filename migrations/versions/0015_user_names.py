"""Each user's Telegram name and @username (D36), to show back to them on the web.

Refreshed whenever they write to the bot or sign in; cleared when they're declined;
deleted with the user. Written by hand.

Revision ID: 0015
Revises: 0014
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0015"
down_revision: str | None = "0014"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("users", sa.Column("display_name", sa.String(length=200), nullable=True))
    op.add_column("users", sa.Column("username", sa.String(length=64), nullable=True))


def downgrade() -> None:
    op.drop_column("users", "username")
    op.drop_column("users", "display_name")
