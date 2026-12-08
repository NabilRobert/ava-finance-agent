"""Fixes the admin made to someone's saved entry (D33 addendum, agreement v4): who, when,
and each changed field before and after.

Content, like the entry: row-level security shows a fix only inside its owner's scope,
as for ledger_entries (0021), and deleting the entry deletes its fixes. The pipeline's
login gets nothing here. Written by hand.

Revision ID: 0030
Revises: 0029
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0030"
down_revision: str | None = "0029"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# As ledger_entries' policy (0021): a person's own rows, or their business's.
USER_OR_BUSINESS = """CASE ava_scope_kind()
    WHEN 'user' THEN user_id = ava_scope_owner() AND business_id IS NULL
    WHEN 'business' THEN business_id = ava_scope_owner()
    ELSE false
END"""


def upgrade() -> None:
    op.create_table(
        "entry_fixes",
        sa.Column("fix_id", sa.Uuid(), primary_key=True),
        sa.Column(
            "entry_id",
            sa.Uuid(),
            sa.ForeignKey("ledger_entries.entry_id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("user_id", sa.Uuid(), nullable=False),  # the entry's owner, for the policy
        sa.Column("business_id", sa.Uuid(), nullable=True),
        sa.Column("admin_id", sa.Uuid(), nullable=False),
        sa.Column("fixed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("changes", postgresql.JSONB(), nullable=False),
    )
    op.create_index("entry_fixes_entry", "entry_fixes", ["entry_id", "fixed_at"])
    op.execute("ALTER TABLE entry_fixes ENABLE ROW LEVEL SECURITY")
    op.execute(f"CREATE POLICY owner_only ON entry_fixes TO ava_app USING ({USER_OR_BUSINESS})")
    op.execute("GRANT SELECT, INSERT ON entry_fixes TO ava_app")


def downgrade() -> None:
    op.drop_table("entry_fixes")
