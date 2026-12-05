"""Smarter categories (D31): words each owner taught Ava, and the `categorise` step.

category_words holds the words a person or business taught Ava by changing a
draft's category; the step kind `categorise` records the model's guess for a
category the rules couldn't find. Written by hand.

Revision ID: 0012
Revises: 0011
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0012"
down_revision: str | None = "0011"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

STEP_KINDS_BEFORE = (
    "gate", "cache_lookup", "route", "find_entries", "search_help", "list_photos", "generate",
    "grounding_check", "check_file", "shrink", "encrypt", "store", "parse", "correct",
)  # fmt: skip
STEP_KINDS_AFTER = (*STEP_KINDS_BEFORE, "categorise")


def _replace_step_kinds(values: tuple[str, ...]) -> None:
    allowed = ", ".join(f"'{value}'" for value in values)
    op.drop_constraint("step_kind", "steps", type_="check")
    op.create_check_constraint("step_kind", "steps", f"step_kind IN ({allowed})")


def upgrade() -> None:
    op.create_table(
        "category_words",
        sa.Column(
            "owner_kind",
            sa.Enum(
                "user",
                "business",
                name="content_owner_kind",
                native_enum=False,
                create_constraint=True,
                length=20,
            ),
            nullable=False,
        ),
        sa.Column("owner_id", sa.Uuid(), nullable=False),
        sa.Column("word", sa.String(length=40), nullable=False),
        sa.Column("category", sa.String(length=40), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("owner_kind", "owner_id", "word"),
    )
    op.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON category_words TO ava_app")
    _replace_step_kinds(STEP_KINDS_AFTER)


def downgrade() -> None:
    _replace_step_kinds(STEP_KINDS_BEFORE)
    op.drop_table("category_words")
