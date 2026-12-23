"""Reporting a sign-in code nobody asked for (D97).

Each code email carries a one-time "Report it" token. `email_code_reports` keeps only its
keyed hash, with the keyed hash of the address it went to and when it stops working.
Using it pauses that address's codes for a day: `email_codes` gains `paused_until`, None
while nothing is paused. Going back drops both, so any pause ends.

Written by hand.

Revision ID: 0059
Revises: 0058
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0059"
down_revision: str | None = "0058"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

KEYED_HASH_LENGTH = 64  # hex of an HMAC-SHA-256, as in content/account_tables.py


def upgrade() -> None:
    op.add_column(
        "email_codes", sa.Column("paused_until", sa.DateTime(timezone=True), nullable=True)
    )
    op.create_table(
        "email_code_reports",
        sa.Column("token_hash", sa.String(KEYED_HASH_LENGTH), primary_key=True),
        sa.Column("address_hash", sa.String(KEYED_HASH_LENGTH), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON email_code_reports TO ava_app")


def downgrade() -> None:
    op.drop_table("email_code_reports")
    op.drop_column("email_codes", "paused_until")
