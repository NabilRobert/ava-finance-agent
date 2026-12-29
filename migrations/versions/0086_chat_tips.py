"""Which tip a person was shown under a saved entry (D152).

`chat_tips` keeps one row per day a tip was shown, in either chat, keyed by the person and
their own day: the key is the "at most one a day" rule, so two saves at the same moment
can't both get one. The rows go with their person (the foreign key cascades). Ava's login
may read and add rows, never change or delete them.

The downgrade drops the table.

Written by hand.

Revision ID: 0086
Revises: 0085
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0086"
down_revision: str | None = "0085"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TIPS = (
    "web",
    "this_month",
    "left",
    "by_category",
    "another_day",
    "receipt_photo",
    "change_category",
    "daily_summary",
    "assets",
    "sheet",
    "report",
    "help",
)  # ava/entries/chat_tip_kinds.py: ChatTip, fixed here as this migration's own copy


def upgrade() -> None:
    op.create_table(
        "chat_tips",
        sa.Column(
            "user_id",
            sa.Uuid(),
            sa.ForeignKey("users.user_id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("shown_on", sa.Date(), nullable=False),
        sa.Column(
            "tip",
            sa.Enum(*TIPS, name="chat_tip", native_enum=False, create_constraint=True, length=20),
            nullable=False,
        ),
        sa.Column("shown_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("user_id", "shown_on", name="chat_tips_pkey"),
    )
    op.execute("GRANT SELECT, INSERT ON chat_tips TO ava_app")


def downgrade() -> None:
    op.drop_table("chat_tips")
