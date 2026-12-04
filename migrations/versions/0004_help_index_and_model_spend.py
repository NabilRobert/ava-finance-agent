"""The help index (pgvector) and the model spend that the cap reads.

Generated with alembic --autogenerate, then the import and grants were added
by hand. Needs the vector extension (ops/db/extensions.sql) first.

Revision ID: 0004
Revises: 0003
"""

from collections.abc import Sequence

import pgvector.sqlalchemy
import sqlalchemy as sa
from alembic import op

revision: str = "0004"
down_revision: str | None = "0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "help_chunks",
        sa.Column("chunk_id", sa.Uuid(), nullable=False),
        sa.Column("context", sa.String(length=20), nullable=False),
        sa.Column("heading_path", sa.String(length=300), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("embedding", pgvector.sqlalchemy.vector.VECTOR(), nullable=False),
        sa.PrimaryKeyConstraint("chunk_id"),
    )
    op.create_table(
        "model_spend",
        sa.Column("day", sa.Date(), nullable=False),
        sa.Column("spent_microusd", sa.BigInteger(), nullable=False),
        sa.PrimaryKeyConstraint("day"),
    )
    op.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON help_chunks, model_spend TO ava_app")


def downgrade() -> None:
    op.drop_table("model_spend")
    op.drop_table("help_chunks")
