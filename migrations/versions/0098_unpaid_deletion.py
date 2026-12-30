"""Deleting accounts that stay unpaid (D160): four tables for the job.

- `deletion_days_told`: the deletion days that reached a frozen person, and when. Nobody is
  deleted without one.
- `unpaid_notes`: what the job told the admin about a person, so each is said once.
- `unpaid_deletion_counts`: a number per day, for the job's own daily cap. No person in it.
- `kept_start_day`: one row, the day plans started as the job saw it, so a setting changed by
  mistake deletes nobody.

The first two go with their person (the foreign keys cascade) and hold no entry, so they have
no row security, like `plan_reminders`. Yosan's own login writes the days it told someone; the
notes, the counts and the start day are the job's, which runs with the owner's login; Yosan's
may read the start day.

The downgrade drops all four: accounts already deleted stay deleted, and everyone else has to
be warned again before the job may delete them.

Written by hand.

Revision ID: 0098
Revises: 0097
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0098"
down_revision: str | None = "0097"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

NOTES = (
    "note IN ('warning_owed', 'told_no_warning', 'told_paused', 'told_proof',"
    " 'told_odd_dates', 'told_failed', 'told_would_delete')"
)


def _person() -> sa.Column[object]:
    return sa.Column(
        "user_id",
        sa.Uuid(),
        sa.ForeignKey("users.user_id", ondelete="CASCADE"),
        primary_key=True,
    )


def upgrade() -> None:
    op.create_table(
        "deletion_days_told",
        _person(),
        sa.Column("named_day", sa.Date(), primary_key=True),
        sa.Column("told_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_warning_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("turned_down_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.execute("GRANT SELECT, INSERT, UPDATE ON deletion_days_told TO ava_app")
    op.create_table(
        "unpaid_notes",
        _person(),
        sa.Column(
            "note",
            sa.String(20),
            sa.CheckConstraint(NOTES, name="unpaid_note"),
            primary_key=True,
        ),
        sa.Column("ends_on", sa.Date(), primary_key=True),
        sa.Column("noted_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_table(
        "unpaid_deletion_counts",
        sa.Column("day", sa.Date(), primary_key=True),
        sa.Column("deleted", sa.Integer(), nullable=False),
        sa.CheckConstraint("deleted > 0", name="unpaid_deletion_count"),
    )
    op.create_table(
        "kept_start_day",
        sa.Column("is_kept", sa.Boolean(), primary_key=True),
        sa.Column("day", sa.Date(), nullable=True),
        sa.Column("told_about", sa.Date(), nullable=True),
        sa.CheckConstraint("is_kept", name="one_kept_start_day"),
    )
    op.execute("GRANT SELECT ON kept_start_day TO ava_app")


def downgrade() -> None:
    op.drop_table("kept_start_day")
    op.drop_table("unpaid_deletion_counts")
    op.drop_table("unpaid_notes")
    op.drop_table("deletion_days_told")
