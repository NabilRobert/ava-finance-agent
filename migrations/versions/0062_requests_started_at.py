"""An index on when requests started, for the run history (D101). Written by hand.

The Logs page lists requests at any age, newest first, a page at a time: each page asks
for the requests that started before the last one listed, ordered by (started_at,
request_id) (src/ava/activity/overview.py: _span). Without an index on that order every
page read the whole requests table, which keeps growing: request metadata stays until its
person is deleted. Proses Yosan's window (the last day or week) uses it too.

Plain CREATE INDEX, as 0042 and 0043: it blocks writes to requests for well under a
second at today's size, and CONCURRENTLY would need to run outside the migration's
transaction.

Revision ID: 0062
Revises: 0061
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0062"
down_revision: str | None = "0061"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_index("requests_started_at", "requests", ["started_at", "request_id"])


def downgrade() -> None:
    op.drop_index("requests_started_at", table_name="requests")
