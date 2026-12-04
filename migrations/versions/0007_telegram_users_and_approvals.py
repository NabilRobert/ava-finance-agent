"""Telegram users waiting for Arthur's approval (D21, D23).

users gains the Telegram id and an approval status (existing rows count as
approved); approval_requests holds a newcomer's Telegram name until Arthur
decides; the refusal reason `awaiting_approval` is allowed. Written by hand.

Revision ID: 0007
Revises: 0006
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0007"
down_revision: str | None = "0006"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

REASONS_BEFORE = (
    "missing_key", "missing_transaction_fields", "unknown_user", "not_a_member",
    "file_too_large", "unsupported_file_type", "overloaded", "budget_exhausted",
)  # fmt: skip
REASONS_AFTER = (*REASONS_BEFORE, "awaiting_approval")
APPROVAL_STATUSES = ("pending", "approved", "declined")


def _replace_refusal_check(reasons: tuple[str, ...]) -> None:
    allowed = ", ".join(f"'{reason}'" for reason in reasons)
    op.drop_constraint("refusal_reason", "requests", type_="check")
    op.create_check_constraint("refusal_reason", "requests", f"refusal_reason IN ({allowed})")


def upgrade() -> None:
    op.add_column("users", sa.Column("telegram_user_id", sa.BigInteger(), nullable=True))
    op.create_unique_constraint("users_telegram_user_id_key", "users", ["telegram_user_id"])
    op.add_column(
        "users",
        sa.Column(
            "approval_status",
            sa.String(length=20),
            nullable=False,
            server_default="approved",
        ),
    )
    statuses = ", ".join(f"'{status}'" for status in APPROVAL_STATUSES)
    op.create_check_constraint("approval_status", "users", f"approval_status IN ({statuses})")
    op.create_table(
        "approval_requests",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("display_name", sa.String(length=200), nullable=False),
        sa.Column("username", sa.String(length=64), nullable=True),
        sa.Column("requested_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.user_id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("user_id"),
    )
    op.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON approval_requests TO ava_app")
    _replace_refusal_check(REASONS_AFTER)


def downgrade() -> None:
    _replace_refusal_check(REASONS_BEFORE)
    op.drop_table("approval_requests")
    op.drop_constraint("approval_status", "users", type_="check")
    op.drop_column("users", "approval_status")
    op.drop_constraint("users_telegram_user_id_key", "users", type_="unique")
    op.drop_column("users", "telegram_user_id")
