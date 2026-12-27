"""Asset drafts now go after 7 days (D127): the ones already waiting get their 7 days from here.

Until agreement v10 they were kept until saved or dropped, so an old draft must not vanish on
the first daily purge after the release. Only that purge reads a draft's `created_at`
(src/ava/deletion/retention.py), so the count restarts by moving it to now. Every row this
touches is saved, dropped or purged within 7 days.

Written by hand.

Revision ID: 0076
Revises: 0075
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0076"
down_revision: str | None = "0075"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("UPDATE holding_drafts SET created_at = now()")


def downgrade() -> None:
    """Nothing to undo: the version before never deletes an asset draft or reads its
    `created_at`. Upgrading again starts the 7 days again, so they never get shorter."""
