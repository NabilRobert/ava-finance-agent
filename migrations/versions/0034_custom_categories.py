"""People's own categories (D60): one row per custom category of a person or a
business, beside the built-in list. A name is unique per owner whatever its case.
Behind row-level security like category_words: Ava's login sees only the scoped owner's
rows (migration 0021). Written by hand.

Revision ID: 0034
Revises: 0033
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0034"
down_revision: str | None = "0033"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

OWNER_COLUMNS = "owner_kind = ava_scope_kind() AND owner_id = ava_scope_owner()"


def _choice(name: str, values: tuple[str, ...]) -> sa.Enum:
    return sa.Enum(*values, name=name, native_enum=False, create_constraint=True, length=20)


def upgrade() -> None:
    op.create_table(
        "custom_categories",
        sa.Column("category_id", sa.Uuid(), primary_key=True),
        sa.Column(
            "owner_kind", _choice("content_owner_kind", ("user", "business")), nullable=False
        ),
        sa.Column("owner_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=40), nullable=False),
        sa.Column(
            "direction",
            _choice("custom_category_direction", ("spending", "income")),
            nullable=False,
        ),
        sa.Column("colour", sa.String(length=20), nullable=False),
        sa.Column("icon", sa.String(length=30), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.execute(
        "CREATE UNIQUE INDEX custom_categories_name "
        "ON custom_categories (owner_kind, owner_id, lower(name))"
    )
    op.execute("ALTER TABLE custom_categories ENABLE ROW LEVEL SECURITY")
    op.execute(f"CREATE POLICY owner_only ON custom_categories TO ava_app USING ({OWNER_COLUMNS})")
    op.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON custom_categories TO ava_app")


def downgrade() -> None:
    op.drop_table("custom_categories")
