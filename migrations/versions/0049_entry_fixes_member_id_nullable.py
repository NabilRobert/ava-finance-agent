"""Let `entry_fixes.user_id` be empty, so a deleted member's id can be cleared (bug 35).

The admin's fixes to a business's entry keep the member who made the entry. A person's own
fixes go with their entries, but a business keeps its entries after a member is deleted,
and the fixes kept the member's id. Deleting the member now clears it, as it already does
on the business's requests. Row security reads `business_id` for business rows, so an
empty `user_id` stays in the business's scope. Written by hand.

Revision ID: 0049
Revises: 0048
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0049"
down_revision: str | None = "0048"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.alter_column("entry_fixes", "user_id", nullable=True)


def downgrade() -> None:
    # Fixes whose member was deleted can't get an id back; they go, as their member did.
    op.execute("DELETE FROM entry_fixes WHERE user_id IS NULL")
    op.alter_column("entry_fixes", "user_id", nullable=False)
