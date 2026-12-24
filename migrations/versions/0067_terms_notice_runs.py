"""One `ava-bot tell-terms` run at a time (D106, bug 119's guard).

Two runs at once would both send to everyone owed the notice. A run now starts by taking
a row in `terms_notice_runs`, which a second run finds and is refused. The row is renewed
with each page and deleted when the run ends; one left by a run that died is taken over
once it is old (agreement/notice_runs.py). The table names no one, so it has no row
security.

Written by hand.

Revision ID: 0067
Revises: 0066
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0067"
down_revision: str | None = "0066"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "terms_notice_runs",
        sa.Column("run_id", sa.Uuid(), primary_key=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("seen_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON terms_notice_runs TO ava_app")


def downgrade() -> None:
    op.drop_table("terms_notice_runs")
