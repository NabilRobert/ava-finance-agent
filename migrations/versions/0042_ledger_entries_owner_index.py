"""Indexes ledger_entries by owner and day, so a person's entries are found without reading
everyone's. Written by hand.

Until now the table had only its primary key, so every lookup by owner (Ask's
find_my_entries, totals, exports, the daily summary) read the whole table and filtered it.
Measured on 1,000,000 synthetic rows (the 2.2 open sign-up capacity check): one person's
entries in a date range took 28 ms on 3 parallel workers without an index and 0.33 ms with
(user_id, occurred_on). The 00:01 summaries for 5,000 people took 139 s against 9 s.

Two indexes, not one, because an entry has exactly one owner (entry_has_one_owner):
a personal entry has user_id and a business entry has business_id. occurred_on comes
second because nearly every lookup also narrows or orders by the day.

A plain CREATE INDEX: it blocks writes to the table while it builds, which takes well under
a second at today's size. CONCURRENTLY would need to run outside the migration's
transaction, which is not worth it at this size.

Revision ID: 0042
Revises: 0041
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0042"
down_revision: str | None = "0041"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_index(
        "ledger_entries_user_day", "ledger_entries", ["user_id", "occurred_on"], unique=False
    )
    op.create_index(
        "ledger_entries_business_day",
        "ledger_entries",
        ["business_id", "occurred_on"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ledger_entries_business_day", table_name="ledger_entries")
    op.drop_index("ledger_entries_user_day", table_name="ledger_entries")
