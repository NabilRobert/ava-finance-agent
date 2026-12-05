"""Entry drafts, and entries with a direction and a category (D20).

ledger_entries gains `direction` (existing rows are spending) and the
parser's `category`; entry_drafts holds a message read into an entry until
the person confirms it; the request kinds `draft` and `confirm` and the step
kinds `parse` and `correct` are allowed. Written by hand.

Revision ID: 0008
Revises: 0007
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0008"
down_revision: str | None = "0007"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

KINDS_BEFORE = ("ask", "attach")
KINDS_AFTER = (*KINDS_BEFORE, "draft", "confirm")
STEP_KINDS_BEFORE = (
    "gate", "cache_lookup", "route", "find_entries", "search_help", "list_photos", "generate",
    "grounding_check", "check_file", "shrink", "encrypt", "store",
)  # fmt: skip
STEP_KINDS_AFTER = (*STEP_KINDS_BEFORE, "parse", "correct")
DIRECTION_CHECK = "direction IN ('spending', 'income')"


def _replace_check(table: str, name: str, column: str, values: tuple[str, ...]) -> None:
    allowed = ", ".join(f"'{value}'" for value in values)
    op.drop_constraint(name, table, type_="check")
    op.create_check_constraint(name, table, f"{column} IN ({allowed})")


def upgrade() -> None:
    _replace_check("requests", "request_kind", "kind", KINDS_AFTER)
    _replace_check("steps", "step_kind", "step_kind", STEP_KINDS_AFTER)
    op.add_column(
        "ledger_entries",
        sa.Column("direction", sa.String(length=20), nullable=False, server_default="spending"),
    )
    op.create_check_constraint("entry_direction", "ledger_entries", DIRECTION_CHECK)
    op.add_column("ledger_entries", sa.Column("category", sa.String(length=40), nullable=True))
    op.create_table(
        "entry_drafts",
        sa.Column("draft_id", sa.Uuid(), nullable=False),
        sa.Column("request_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("business_id", sa.Uuid(), nullable=True),
        sa.Column("transaction_name", sa.String(length=200), nullable=False),
        sa.Column("amount_minor", sa.BigInteger(), nullable=True),
        sa.Column("amount_choices", postgresql.JSONB(), nullable=True),
        sa.Column("currency", sa.String(length=3), nullable=False),
        sa.Column("direction", sa.String(length=20), nullable=False),
        sa.Column("category", sa.String(length=40), nullable=True),
        sa.Column("occurred_on", sa.Date(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(DIRECTION_CHECK, name="entry_direction"),
        sa.ForeignKeyConstraint(["user_id"], ["users.user_id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["business_id"], ["businesses.business_id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("draft_id"),
    )
    op.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON entry_drafts TO ava_app")


def downgrade() -> None:
    op.drop_table("entry_drafts")
    op.drop_column("ledger_entries", "category")
    op.drop_constraint("entry_direction", "ledger_entries", type_="check")
    op.drop_column("ledger_entries", "direction")
    _replace_check("steps", "step_kind", "step_kind", STEP_KINDS_BEFORE)
    _replace_check("requests", "request_kind", "kind", KINDS_BEFORE)
