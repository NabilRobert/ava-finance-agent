"""WhatsApp's clauses as an opt-in notice (D90): accepted when someone starts on WhatsApp.

- `feature_choices.feature` gains "whatsapp": signing up in the chat, or connecting an
  account, records that the person accepted WhatsApp's clauses, in the version shown.
  Telegram and web users are never asked (D49: a new data use is opt-in).
- `whatsapp_connect_codes.claimed_phone` goes: a claim kept the phone before anything was
  accepted. "ya" now writes it, in the transaction that records the acceptance. In its
  place `claimed_notice_version` keeps which version of the clauses the question showed.
  Codes live 5 minutes, so the downgrade's empty column loses nothing that matters.

Written by hand.

Revision ID: 0051
Revises: 0050
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0051"
down_revision: str | None = "0050"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

FEATURES_BEFORE = ("assets", "google_sheet", "google_sheet_entries")
FEATURES_AFTER = (*FEATURES_BEFORE, "whatsapp")
PHONE_CHARS = 20  # as 0046


def _set_features(values: tuple[str, ...]) -> None:
    allowed = ", ".join(f"'{value}'" for value in values)
    op.drop_constraint("feature", "feature_choices", type_="check")
    op.create_check_constraint("feature", "feature_choices", f"feature IN ({allowed})")


def upgrade() -> None:
    _set_features(FEATURES_AFTER)
    op.drop_column("whatsapp_connect_codes", "claimed_phone")
    op.add_column(
        "whatsapp_connect_codes", sa.Column("claimed_notice_version", sa.Integer(), nullable=True)
    )


def downgrade() -> None:
    op.drop_column("whatsapp_connect_codes", "claimed_notice_version")
    op.add_column(
        "whatsapp_connect_codes",
        sa.Column("claimed_phone", sa.String(PHONE_CHARS), nullable=True),
    )
    op.execute("DELETE FROM feature_choices WHERE feature = 'whatsapp'")
    _set_features(FEATURES_BEFORE)
