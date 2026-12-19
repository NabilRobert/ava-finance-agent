"""Shared category words (D81): a word that 3 or more different people filed under the
same built-in spending category ("kopi" -> Makan), so everyone's entries with it skip the
model's guess.

The table holds no owner: only the word, the category and how many people agree. The
daily owner job rebuilds it from `category_words` (src/ava/shared_words.py), so a
deleted person's words drop out at the next rebuild. Yosan's login only reads it.
Written by hand.

Revision ID: 0048
Revises: 0045 (re-pointed at sign-in's 0047 when both are on the shared branch)
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0048"
down_revision: str | None = "0045"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "shared_category_words",
        sa.Column("word", sa.String(40), primary_key=True),
        sa.Column("category", sa.String(40), nullable=False),
        sa.Column("people", sa.Integer, nullable=False),
        sa.Column("built_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("people >= 3", name="shared_by_three_or_more"),
    )
    op.execute("GRANT SELECT ON shared_category_words TO ava_app")


def downgrade() -> None:
    op.drop_table("shared_category_words")
