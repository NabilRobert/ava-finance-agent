"""Who asked for a pending deletion (D91, bug 74): the person, the admin, or a Block.

Unblock and the admin's Undo used to cancel whatever deletion was pending, including one
the person had asked for themselves. Now each removes only the kind it made, and a
person's own request, which withdraws their consent (D35), stays theirs to undo.

Rows already waiting are the person's: before D91 only people asked, and 0050 to 0053
deploy together. A downgrade forgets who asked: after 0053 down and up again, every
pending deletion, a Block's or the admin's included, reads as the person's.

Written by hand.

Revision ID: 0053
Revises: 0052
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0053"
down_revision: str | None = "0052"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

REQUESTERS = ("person", "admin", "block")


def upgrade() -> None:
    allowed = ", ".join(f"'{requester}'" for requester in REQUESTERS)
    op.add_column(
        "pending_deletions",
        sa.Column("requested_by", sa.String(16), nullable=False, server_default="person"),
    )
    op.create_check_constraint("requested_by", "pending_deletions", f"requested_by IN ({allowed})")


def downgrade() -> None:
    op.drop_column("pending_deletions", "requested_by")
