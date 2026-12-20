"""The blocked list (D91): keyed fingerprints of a blocked person's chat identifiers.

When the daily purge deletes a blocked person, it first keeps an HMAC of their Telegram user
id, WhatsApp id and phone, so the same account can't sign up again at once. Only the
fingerprint, which kind of identifier it was, and the day it was listed: no name, no Yosan
id, nothing that leads back to the person.

The owner's login (the purge) writes it. Ava's login only reads it, at sign-up, and deletes
an entry the admin removes; it never adds one.

Written by hand.

Revision ID: 0052
Revises: 0051
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0052"
down_revision: str | None = "0051"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

KINDS = ("telegram", "whatsapp", "phone")


def upgrade() -> None:
    allowed = ", ".join(f"'{kind}'" for kind in KINDS)
    op.create_table(
        "blocked_fingerprints",
        sa.Column("fingerprint", sa.String(64), primary_key=True),
        sa.Column("identifier_kind", sa.String(16), nullable=False),
        sa.Column("listed_on", sa.Date(), nullable=False),
        sa.CheckConstraint(f"identifier_kind IN ({allowed})", name="identifier_kind"),
    )
    op.execute("GRANT SELECT, DELETE ON blocked_fingerprints TO ava_app")


def downgrade() -> None:
    op.drop_table("blocked_fingerprints")
