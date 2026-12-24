"""Telling people in chat once that the terms changed (D106).

`users` gains two numbers, both None to begin with:
- `terms_told_version`: the newest agreement version this person was told about in chat.
  `ava-bot tell-terms` tells everyone below the current version once, then sets it.
- `terms_notice_queued_version`: a version waiting for a WhatsApp-only person's next reply,
  since Yosan never writes first there (D89). That run queues it; the reply clears it.

Nothing is backfilled: nobody has been told in chat yet.

Written by hand.

Revision ID: 0066
Revises: 0065
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0066"
down_revision: str | None = "0065"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("users", sa.Column("terms_told_version", sa.Integer(), nullable=True))
    op.add_column("users", sa.Column("terms_notice_queued_version", sa.Integer(), nullable=True))


def downgrade() -> None:
    op.drop_column("users", "terms_notice_queued_version")
    op.drop_column("users", "terms_told_version")
