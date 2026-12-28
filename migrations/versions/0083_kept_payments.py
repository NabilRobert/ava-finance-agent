"""Records of payments that outlive the account (D145).

`kept_payments` holds one row per approved payment of a deleted person: what was paid, when,
and the username and name they had. It has no link to a person's row, so nothing in it goes
with a person or leads back to one. The deletion writes it with the owner's login; Ava only
reads it, for the admin's income.

The downgrade drops the table.

Written by hand.

Revision ID: 0083
Revises: 0082
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0083"
down_revision: str | None = "0082"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "kept_payments",
        sa.Column("request_id", sa.Uuid(), primary_key=True),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("code", sa.String(5), nullable=False),
        sa.Column(
            "plan",
            sa.String(20),
            sa.CheckConstraint("plan IN ('gratis', 'pribadi')", name="kept_payment_plan"),
            nullable=False,
        ),
        sa.Column("months", sa.SmallInteger(), nullable=False),
        sa.Column("amount_minor", sa.BigInteger(), nullable=False),
        sa.Column("currency", sa.String(3), nullable=False),
        sa.Column("returned_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("first_day", sa.Date(), nullable=True),
        sa.Column("last_day", sa.Date(), nullable=True),
        sa.Column("username", sa.String(64), nullable=True),
        sa.Column("display_name", sa.String(200), nullable=True),
        sa.Column("deleted_on", sa.Date(), nullable=False),
    )
    op.execute("GRANT SELECT ON kept_payments TO ava_app")


def downgrade() -> None:
    op.drop_table("kept_payments")
