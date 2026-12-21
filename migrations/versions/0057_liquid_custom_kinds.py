"""Whether a person's own asset kind is liquid (D95).

`custom_holding_kinds` gains `is_liquid`. The Assets page splits what is owned into liquid
(spendable now, or sold within a few days) and the rest. The fixed kinds' answer is in code
(src/ava/holdings/worth.py: LIQUID_KINDS); a person's own kind takes theirs from here, off
until they switch it on, so an unknown kind never overstates what can be spent. An owed kind
is always false: a debt is never liquid. The table's grant covers the new column.

Written by hand.

Revision ID: 0057
Revises: 0055
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0057"
# 0056 (the blocked list's email kind) is on feat/web-signup, not yet on main, so this
# revises 0055 for now: re-pointed to 0056 when feat/web-signup lands first (it merges before
# feat/small-changes), so there is one alembic head.
down_revision: str | None = "0055"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "custom_holding_kinds",
        sa.Column("is_liquid", sa.Boolean(), nullable=False, server_default=sa.false()),
    )


def downgrade() -> None:
    op.drop_column("custom_holding_kinds", "is_liquid")
