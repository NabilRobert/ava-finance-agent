"""The ingest reads price_fetches (slice A5), so it gets the index every ingested table has:
(updated_at, fetch_id), the order the ingest pages through a table in. Written by hand.

Revision ID: 0039
Revises: 0038
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0039"
down_revision: str | None = "0038"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_index(
        "price_fetches_updated_at_key", "price_fetches", ["updated_at", "fetch_id"], unique=False
    )


def downgrade() -> None:
    op.drop_index("price_fetches_updated_at_key", table_name="price_fetches")
