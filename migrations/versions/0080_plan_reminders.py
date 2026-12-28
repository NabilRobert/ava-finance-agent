"""Reminders before a plan ends, and the approved emails (D137, D138).

`plan_reminders` holds one row per reminder owed (ends_soon, last_day, on_gratis) for one
plan end, with a column per channel that has told it. It goes with its person (the foreign
key cascades) and holds no entry, so it has no row security, like `paid_periods`.
`payment_requests.approved_emailed_at` marks the one "approved" email a request sends.

It comes after 0081 (the bell), which landed first, so the branch keeps one head. The
downgrade drops the table and the column.

Written by hand.

Revision ID: 0080
Revises: 0081
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0080"
down_revision: str | None = "0081"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

KINDS = "kind IN ('ends_soon', 'last_day', 'on_gratis')"


def upgrade() -> None:
    op.create_table(
        "plan_reminders",
        sa.Column(
            "user_id",
            sa.Uuid(),
            sa.ForeignKey("users.user_id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column(
            "kind",
            sa.String(20),
            sa.CheckConstraint(KINDS, name="plan_reminder_kind"),
            primary_key=True,
        ),
        sa.Column("ends_on", sa.Date(), primary_key=True),
        sa.Column("owed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("told_in_chat_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("emailed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("seen_on_web_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.execute("GRANT SELECT, INSERT, UPDATE ON plan_reminders TO ava_app")
    op.add_column(
        "payment_requests",
        sa.Column("approved_emailed_at", sa.DateTime(timezone=True), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("payment_requests", "approved_emailed_at")
    op.drop_table("plan_reminders")
