"""The admin's fixes to someone's saved entry (D33 addendum, agreement v4).

One row per fix: who made it, when, and each changed field before and after. Content,
like the entry it belongs to: row-level security keeps it in its owner's scope
(migration 0030), and deleting the entry deletes its fixes.
"""

from sqlalchemy import Boolean, Column, DateTime, ForeignKey, Index, Table, Uuid, false
from sqlalchemy.dialects.postgresql import JSONB

from ava.database.schema import metadata

entry_fixes = Table(
    "entry_fixes",
    metadata,
    Column("fix_id", Uuid, primary_key=True),
    Column(
        "entry_id", Uuid, ForeignKey("ledger_entries.entry_id", ondelete="CASCADE"), nullable=False
    ),
    # The entry's owner, for the policy; empty once a business member is deleted (bug 35).
    Column("user_id", Uuid, nullable=True),
    Column("business_id", Uuid, nullable=True),
    Column("admin_id", Uuid, nullable=False),
    Column("fixed_at", DateTime(timezone=True), nullable=False),
    # {"category": {"before": "Makan", "after": "Hiburan"}, ...}
    Column("changes", JSONB, nullable=False),
    # Owed to someone whose only chat is WhatsApp: told with their next reply (D89).
    Column("whatsapp_due", Boolean, nullable=False, server_default=false()),
    Index("entry_fixes_entry", "entry_id", "fixed_at"),
    # Each owner's fixes, as the policy reads them (migration 0043).
    Index("entry_fixes_user", "user_id", "business_id"),
    Index("entry_fixes_business", "business_id"),
)
