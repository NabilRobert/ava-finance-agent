"""Owner indexes on the seven owner-scoped tables that had none. Written by hand.

0042 indexed ledger_entries, the big one. These seven had no index on their owner either,
so each lookup or deletion by owner read the whole table, and so did their row-level
security policies (0021, 0030), which filter every read by owner. Each index follows how
the table is read:

- attachments: the owner columns its policy checks, then created_at, the order receipts
  are listed in (receipts.py), exported and deleted with their owner (deletion.py);
- business_invites: business_id, for deleting a business (its invites cascade);
- deletions: the owner columns, for the deletion list's lookup by owner
  (deletion_list.py);
- entry_drafts and entry_fixes: the shape of ledger_entries' policy (USER_OR_BUSINESS),
  a person's rows (user_id with business_id empty) or a business's (business_id);
- holding_amounts: user_id, then on_day, the order a person's history is read in
  (worth_store.py, holding_edits.py);
- holding_drafts: user_id, for a person's drafts and deleting them (holding_deletion.py).

Plain CREATE INDEX, as 0042: each blocks writes to its table for well under a second at
today's sizes, and CONCURRENTLY would need to run outside the migration's transaction.

Revision ID: 0043
Revises: 0042
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0043"
down_revision: str | None = "0042"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# (index name, table, columns)
INDEXES = (
    ("attachments_owner", "attachments", ["owner_kind", "owner_id", "created_at"]),
    ("business_invites_business", "business_invites", ["business_id"]),
    ("deletions_owner", "deletions", ["owner_kind", "owner_id"]),
    ("entry_drafts_user", "entry_drafts", ["user_id", "business_id"]),
    ("entry_drafts_business", "entry_drafts", ["business_id"]),
    ("entry_fixes_user", "entry_fixes", ["user_id", "business_id"]),
    ("entry_fixes_business", "entry_fixes", ["business_id"]),
    ("holding_amounts_owner_day", "holding_amounts", ["user_id", "on_day"]),
    ("holding_drafts_owner", "holding_drafts", ["user_id"]),
)


def upgrade() -> None:
    for name, table, columns in INDEXES:
        op.create_index(name, table, columns, unique=False)


def downgrade() -> None:
    for name, table, _columns in reversed(INDEXES):
        op.drop_index(name, table_name=table)
