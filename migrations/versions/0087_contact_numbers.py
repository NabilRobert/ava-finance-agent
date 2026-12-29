"""The number a person gives so the operator can reach them about a payment (D153).

`contact_numbers` keeps one per person, in one form (E.164, "+" and the digits). It is a
table of its own, not a column of `users`, so nothing that reads people brings it along. The
row goes with its person (the foreign key cascades). Like `account_emails` it has no
row-level security: the admin's list reads it for every payer. Ava's login may add, change
and delete rows.

The downgrade drops the table, and the numbers with it.

Written by hand.

Revision ID: 0087
Revises: 0086
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0087"
down_revision: str | None = "0086"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

NUMBER_CHARS = 16  # "+" and the 15 digits E.164 allows


def upgrade() -> None:
    op.create_table(
        "contact_numbers",
        sa.Column(
            "user_id",
            sa.Uuid(),
            sa.ForeignKey("users.user_id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("number", sa.String(NUMBER_CHARS), nullable=False),
        sa.Column("saved_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON contact_numbers TO ava_app")


def downgrade() -> None:
    op.drop_table("contact_numbers")
