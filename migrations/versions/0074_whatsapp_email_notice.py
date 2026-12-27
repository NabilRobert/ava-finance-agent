"""A WhatsApp-only person is told when an email is added to or changed on their account
(bug 138b).

Someone who got into a web session could add an email, and then sign in with codes sent to
it. Nobody was told. Telegram people now hear at once with a "Not me" button; Yosan never
writes first on WhatsApp, so `users` gains `email_notice_due_at`, which waits for the next
message as `password_notice_due_at` does (0055). It keeps only the time: the address is
already on the account. None when nothing is owed.

The downgrade drops the column, a waiting notice included: the code before this one never
reads it, and the email itself stays.

Written by hand.

Revision ID: 0074
Revises: 0073
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0074"
down_revision: str | None = "0073"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "users", sa.Column("email_notice_due_at", sa.DateTime(timezone=True), nullable=True)
    )


def downgrade() -> None:
    op.drop_column("users", "email_notice_due_at")
