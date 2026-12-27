"""Two more notices owed to a WhatsApp-only person: a pause's change and a web sign-in (D117).

Telegram people hear at once that the admin paused or unpaused their account, and that
someone signed in on the web. Yosan never writes first on WhatsApp, so `users` gains
`freeze_notice_due_at` and `signin_notice_due_at`, which wait for their next message as
`password_notice_due_at` does (0055). Each keeps only a time: not the admin's reason, nor
the browser that signed in. None when nothing is owed.

The downgrade drops both columns, waiting notices included: the code before this one never
reads them, and the pause and the sign-in themselves are kept elsewhere.

Written by hand.

Revision ID: 0072
Revises: 0071
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0072"
down_revision: str | None = "0071"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

NOTICE_COLUMNS = ("freeze_notice_due_at", "signin_notice_due_at")


def upgrade() -> None:
    for name in NOTICE_COLUMNS:
        op.add_column("users", sa.Column(name, sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    for name in reversed(NOTICE_COLUMNS):
        op.drop_column("users", name)
