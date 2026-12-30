"""Deleting accounts that stay unpaid (D160): six tables for the job.

- `deletion_days_told`: the deletion days that reached a frozen person, and when. Nobody is
  deleted without one.
- `unpaid_notes`: what the job told the admin about a person, so each is said once.
- `unpaid_deletion_counts`: a number per day, for the job's own daily cap. No person in it.
- `kept_start_day`: one row, the day plans started as the job saw it, so a setting changed by
  mistake deletes nobody.
- `unpaid_holds_ended`: when a person's pause, undone deletion or time as a test user ended, or
  a cut free month was given back, so a warning from before it no longer counts. Two triggers
  write it, as these are sometimes changed by hand.
- `everyones_wait`: one row, when the wait started over for everyone, for the same reason: plans
  were switched on again, or a backup was restored.

The first two and the holds go with their person (the foreign keys cascade) and hold no entry,
so they have no row security, like `plan_reminders`. Yosan's own login writes the days it told
someone; the notes, the counts and the start day are the job's, which runs with the owner's
login; Yosan's may read the start day. Both write the last two.

The downgrade drops all six: accounts already deleted stay deleted, and everyone else has to
be warned again before the job may delete them.

It follows 0099 although its number is lower: it was numbered first, and 0099 was released first.

Written by hand.

Revision ID: 0098
Revises: 0099
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0098"
down_revision: str | None = "0099"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

NOTES = (
    "note IN ('warning_owed', 'told_no_warning', 'told_paused', 'told_proof',"
    " 'told_odd_dates', 'told_failed', 'told_would_delete')"
)

# clock_timestamp(), not now(): that is when the transaction began, which is too early when it
# had to wait for the person's lock.
KEEP_HOLD_ENDED = """
CREATE FUNCTION keep_unpaid_hold_ended(person uuid) RETURNS void
LANGUAGE sql AS $$
    INSERT INTO unpaid_holds_ended (user_id, ended_at)
    SELECT user_id, clock_timestamp() FROM users WHERE user_id = person
    ON CONFLICT (user_id) DO UPDATE SET ended_at = excluded.ended_at
$$
"""
# A pause ended, a test user became anyone else, or the admin gave a cut free month back
# (D161), which can be over already, so they stay unpaid.
PERSON_FUNCTION = """
CREATE FUNCTION unpaid_hold_lifted() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    PERFORM keep_unpaid_hold_ended(NEW.user_id);
    RETURN NULL;
END
$$
"""
PERSON_TRIGGER = """
CREATE TRIGGER users_unpaid_hold_lifted AFTER UPDATE OF frozen_at, is_test_user, free_month_ends_on
ON users
FOR EACH ROW WHEN ((OLD.frozen_at IS NOT NULL AND NEW.frozen_at IS NULL)
    OR (OLD.is_test_user AND NOT NEW.is_test_user)
    OR (OLD.free_month_ends_on IS NOT NULL AND NEW.free_month_ends_on IS NULL))
EXECUTE FUNCTION unpaid_hold_lifted()
"""
# A deletion was undone. When it was carried out the person is gone, so nothing is kept.
UNDO_FUNCTION = """
CREATE FUNCTION unpaid_deletion_undone() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    PERFORM keep_unpaid_hold_ended(OLD.owner_id);
    RETURN NULL;
END
$$
"""
UNDO_TRIGGER = """
CREATE TRIGGER pending_deletions_undone AFTER DELETE ON pending_deletions
FOR EACH ROW WHEN (OLD.owner_kind = 'user') EXECUTE FUNCTION unpaid_deletion_undone()
"""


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
        sa.Column("restarted_at", sa.DateTime(timezone=True), nullable=True),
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
    _create_restarts()


def _create_restarts() -> None:
    """What starts the wait before a deletion over, besides a payment turned down."""
    op.create_table(
        "unpaid_holds_ended",
        _person(),
        sa.Column("ended_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_table(
        "everyones_wait",
        sa.Column("is_kept", sa.Boolean(), primary_key=True),
        sa.Column("are_plans_off", sa.Boolean(), nullable=False),
        sa.Column("started_over_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("written_in", sa.String(40), nullable=False),
        sa.CheckConstraint("is_kept", name="one_everyones_wait"),
    )
    op.execute("GRANT SELECT, INSERT, UPDATE ON unpaid_holds_ended, everyones_wait TO ava_app")
    for statement in (
        KEEP_HOLD_ENDED,
        PERSON_FUNCTION,
        PERSON_TRIGGER,
        UNDO_FUNCTION,
        UNDO_TRIGGER,
    ):
        op.execute(statement)


def downgrade() -> None:
    op.execute("DROP TRIGGER pending_deletions_undone ON pending_deletions")
    op.execute("DROP TRIGGER users_unpaid_hold_lifted ON users")
    op.execute("DROP FUNCTION unpaid_deletion_undone()")
    op.execute("DROP FUNCTION unpaid_hold_lifted()")
    op.execute("DROP FUNCTION keep_unpaid_hold_ended(uuid)")
    op.drop_table("everyones_wait")
    op.drop_table("unpaid_holds_ended")
    op.drop_table("kept_start_day")
    op.drop_table("unpaid_deletion_counts")
    op.drop_table("unpaid_notes")
    op.drop_table("deletion_days_told")
