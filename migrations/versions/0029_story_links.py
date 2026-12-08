"""Which save request kept a draft from the Ask thread, so Proses Yosan can tell the whole
story of an entry: the message, what Yosan read, any change, and the save (D33).

`confirm_request_id` is set when a draft shown in the thread is saved; it stays empty for
drafts saved before this, and for those turned down (no request records a "don't save").
Content side only: the metadata tables still hold no content. Written by hand.

Revision ID: 0029
Revises: 0028
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0029"
down_revision: str | None = "0028"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("chat_messages", sa.Column("confirm_request_id", sa.Uuid))


def downgrade() -> None:
    op.drop_column("chat_messages", "confirm_request_id")
