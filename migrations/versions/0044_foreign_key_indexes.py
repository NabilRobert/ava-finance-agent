"""Indexes on the seven foreign keys that had none. Written by hand.

0042 and 0043 indexed each table by its owner. These foreign keys were left: when the row
they point at is deleted, Postgres finds the rows to delete or clear by this column, so
without an index each such delete read the whole child table.

- attachments.entry_id and chat_messages.entry_id: every entry deletion (the attachments
  go with it; a chat message keeps its text and loses the link);
- holding_drafts.holding_id: every holding deletion;
- memberships, join_requests and chat_messages by business_id: deleting a business;
- business_invites.created_by: deleting the person who made the invite.

Plain CREATE INDEX, as 0042: each blocks writes to its table for well under a second at
today's sizes, and CONCURRENTLY would need to run outside the migration's transaction.

Revision ID: 0044
Revises: 0043
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0044"
down_revision: str | None = "0043"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# (index name, table, column)
INDEXES = (
    ("attachments_entry", "attachments", "entry_id"),
    ("chat_messages_entry", "chat_messages", "entry_id"),
    ("holding_drafts_holding", "holding_drafts", "holding_id"),
    ("memberships_business", "memberships", "business_id"),
    ("join_requests_business", "join_requests", "business_id"),
    ("chat_messages_business", "chat_messages", "business_id"),
    ("business_invites_creator", "business_invites", "created_by"),
)


def upgrade() -> None:
    for name, table, column in INDEXES:
        op.create_index(name, table, [column], unique=False)


def downgrade() -> None:
    for name, table, _column in reversed(INDEXES):
        op.drop_index(name, table_name=table)
