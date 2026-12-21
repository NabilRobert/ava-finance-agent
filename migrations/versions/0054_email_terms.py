"""The email clause as an opt-in notice (D92): accepted when an existing account adds an email.

`feature_choices.feature` gains "email". Adding an email brings a new kind of data (the
address, and a password hash if one is set), which D49 says needs acceptance. Only people
who add one are asked, on the Account page before the code is sent; the row is written in
the transaction that saves the verified address.

Written by hand.

Revision ID: 0054
Revises: 0053
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0054"
down_revision: str | None = "0053"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

FEATURES_BEFORE = ("assets", "google_sheet", "google_sheet_entries", "whatsapp")
FEATURES_AFTER = (*FEATURES_BEFORE, "email")


def _set_features(values: tuple[str, ...]) -> None:
    allowed = ", ".join(f"'{value}'" for value in values)
    op.drop_constraint("feature", "feature_choices", type_="check")
    op.create_check_constraint("feature", "feature_choices", f"feature IN ({allowed})")


def upgrade() -> None:
    _set_features(FEATURES_AFTER)


def downgrade() -> None:
    op.execute("DELETE FROM feature_choices WHERE feature = 'email'")
    _set_features(FEATURES_BEFORE)
