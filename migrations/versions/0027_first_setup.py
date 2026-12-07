"""The first setup after approval (D43): when a person finished or skipped it, and whether
their language was chosen.

`setup_done_at` stays empty until the person answers the setup (language, home currency,
the daily summary's time and their time zone) or skips it, on Telegram or the web; while
it is empty, both offer the setup again. `language_chosen` marks a language picked in the
setup, which Telegram's own language code then never overwrites (approvals.py). Written by
hand.

Revision ID: 0027
Revises: 0026
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0027"
down_revision: str | None = "0026"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("users", sa.Column("setup_done_at", sa.DateTime(timezone=True)))
    op.add_column(
        "users",
        sa.Column("language_chosen", sa.Boolean, nullable=False, server_default=sa.false()),
    )


def downgrade() -> None:
    op.drop_column("users", "language_chosen")
    op.drop_column("users", "setup_done_at")
