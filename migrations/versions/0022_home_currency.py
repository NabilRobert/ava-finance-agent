"""Give each person a home currency, rupiah or yen, rupiah for everyone so far (D39).

Plain digits in a message are read in it. users is not under row-level security, so
the column needs no policy. Written by hand.

Revision ID: 0022
Revises: 0021
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0022"
down_revision: str | None = "0021"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "users",
        sa.Column("home_currency", sa.String(3), nullable=False, server_default="IDR"),
    )
    op.create_check_constraint("home_currency", "users", "home_currency IN ('IDR', 'JPY')")


def downgrade() -> None:
    op.drop_constraint("home_currency", "users", type_="check")
    op.drop_column("users", "home_currency")
