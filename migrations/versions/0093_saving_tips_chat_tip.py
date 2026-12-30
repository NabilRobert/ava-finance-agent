"""The tip "cara hemat" under a saved entry: `chat_tips.tip` may hold `saving_tips`.

The tip suggests asking for D156's saving tips. The column is text with a CHECK listing its
values, so the new value replaces the constraint, as 0091 did for routes. A migration is a
snapshot, so the lists are written out rather than read from 0086 or the enum.

The downgrade deletes the rows that hold the new value first, or the old CHECK refuses
them: those people may see the day's tip again, nothing more.

Written by hand.

Revision ID: 0093
Revises: 0092
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0093"
down_revision: str | None = "0092"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TIPS_BEFORE = (
    "web", "this_month", "left", "by_category", "another_day", "receipt_photo",
    "change_category", "daily_summary", "assets", "sheet", "report", "help",
)  # fmt: skip
TIPS_AFTER = (*TIPS_BEFORE, "saving_tips")


def _replace_tips(tips: tuple[str, ...]) -> None:
    allowed = ", ".join(f"'{tip}'" for tip in tips)
    op.drop_constraint("chat_tip", "chat_tips", type_="check")
    op.create_check_constraint("chat_tip", "chat_tips", f"tip IN ({allowed})")


def upgrade() -> None:
    _replace_tips(TIPS_AFTER)


def downgrade() -> None:
    op.execute("DELETE FROM chat_tips WHERE tip = 'saving_tips'")
    _replace_tips(TIPS_BEFORE)
