"""A holding's own note, "Keterangan" (slice A6a): `holdings.description`, at most 500
characters, empty for none.

It is checked like the name before it is kept (no card or account numbers) and is never
sent to the model by Ask. A change to it raises the person's data version through 0035's
trigger on holdings, as any other change to a holding does. Written by hand.

Revision ID: 0037
Revises: 0036
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0037"
down_revision: str | None = "0036"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

MAX_DESCRIPTION_CHARS = 500  # as ava.request.fields.MAX_HOLDING_DESCRIPTION_CHARS when written


def upgrade() -> None:
    op.add_column(
        "holdings",
        sa.Column("description", sa.String(length=MAX_DESCRIPTION_CHARS), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("holdings", "description")
