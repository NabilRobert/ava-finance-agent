"""Businesses that wait for Arthur, invite links, and members who ask to join (D23).

businesses gain a name and an approval status, and memberships an approval
status (existing rows count as approved); business_invites holds the hash
of each invite link's token, never the token; join_requests holds a joining
person's Telegram name until Arthur decides. Written by hand.

Revision ID: 0009
Revises: 0008
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0009"
down_revision: str | None = "0008"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

APPROVAL_CHECK = "approval_status IN ('pending', 'approved', 'declined')"


def _add_approval_status(table: str) -> None:
    op.add_column(
        table,
        sa.Column(
            "approval_status", sa.String(length=20), nullable=False, server_default="approved"
        ),
    )
    op.create_check_constraint("approval_status", table, APPROVAL_CHECK)


def upgrade() -> None:
    op.add_column("businesses", sa.Column("name", sa.String(length=100), nullable=True))
    _add_approval_status("businesses")
    _add_approval_status("memberships")
    op.create_table(
        "business_invites",
        sa.Column("token_hash", sa.String(length=64), nullable=False),
        sa.Column("business_id", sa.Uuid(), nullable=False),
        sa.Column("created_by", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["business_id"], ["businesses.business_id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["created_by"], ["users.user_id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("token_hash"),
    )
    op.create_table(
        "join_requests",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("business_id", sa.Uuid(), nullable=False),
        sa.Column("display_name", sa.String(length=200), nullable=False),
        sa.Column("username", sa.String(length=64), nullable=True),
        sa.Column("requested_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.user_id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["business_id"], ["businesses.business_id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("user_id", "business_id"),
    )
    op.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON business_invites, join_requests TO ava_app")


def downgrade() -> None:
    op.drop_table("join_requests")
    op.drop_table("business_invites")
    for table in ("memberships", "businesses"):
        op.drop_constraint("approval_status", table, type_="check")
        op.drop_column(table, "approval_status")
    op.drop_column("businesses", "name")
