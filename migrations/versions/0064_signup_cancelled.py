"""A web sign-up can be cancelled before it connects a chat (bugs 111 and 112).

`users` gains `signup_cancelled_at`: when a pending email sign-up with no chat was cancelled,
by its own page's "Cancel sign-up" or by the inbox's owner adding the address to another
account. Cancelling frees the address at once; the row itself goes at the next daily purge,
since Ava's own login may not delete people (0019). None for every other account. Nothing
is backfilled.

Written by hand.

Revision ID: 0064
Revises: 0063
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0064"
down_revision: str | None = "0063"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "users", sa.Column("signup_cancelled_at", sa.DateTime(timezone=True), nullable=True)
    )


def downgrade() -> None:
    op.drop_column("users", "signup_cancelled_at")
