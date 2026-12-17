"""A lost sheet is told once on Telegram (A6a, design section 3): `sheet_connections` gains
`lost_told_at`, and `lost_sheets_to_tell` lists the losses not yet told.

A sheet is lost when Google says not found or no edit access. The bot asks for the losses
every minute, as it asks for daily summaries, sends one message each and records the loss
it told (its `lost_at`), so a person hears of each loss once: a loss after the sheet was
shared again has a later `lost_at` and is told again.

`sheet_connections` has row-level security, so the bot's cross-person list is read through
a SECURITY DEFINER function, like 0038's `connected_sheet_people`. It returns ids, times
and an error kind only: never the sealed sheet id. Written by hand.

Revision ID: 0040
Revises: 0039
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0040"
down_revision: str | None = "0039"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

LOST_TO_TELL_FUNCTION = """
CREATE FUNCTION lost_sheets_to_tell()
RETURNS TABLE (user_id uuid, lost_at timestamptz, lost_reason varchar)
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public AS $$
    SELECT user_id, lost_at, lost_reason FROM sheet_connections
    WHERE status = 'lost' AND lost_at IS NOT NULL
      AND (lost_told_at IS NULL OR lost_told_at < lost_at)
    ORDER BY lost_at
$$
"""


def upgrade() -> None:
    op.add_column(
        "sheet_connections",
        sa.Column("lost_told_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.execute(LOST_TO_TELL_FUNCTION)


def downgrade() -> None:
    op.execute("DROP FUNCTION lost_sheets_to_tell()")
    op.drop_column("sheet_connections", "lost_told_at")
