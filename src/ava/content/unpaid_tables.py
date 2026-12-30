"""What Yosan keeps about accounts frozen for not paying (D160, migration 0098).

`deletion_days_told`: each deletion day that reached a person while frozen, in the last
warning or in a reply. Nobody is deleted without one (ava/plans/unpaid_decision.py).

`unpaid_notes`: what the deletion job remembers about a person, so the admin hears each thing
once for each plan end.

Both go with their person (the foreign keys cascade). They hold no entry, so no row security,
and they aren't exported: they say only what Yosan told them.

`unpaid_deletion_counts`: how many were deleted for not paying, a number per day and nobody's
id, so those deletions have a daily cap of their own.

`kept_start_day`: the day plans started, as the job has seen it, in one row. A setting that was
changed since must not delete anybody (ava/deletion/start_day.py).

`unpaid_holds_ended`: when something that kept an unpaid person last ended: their pause, a
deletion they undid, being a test user, or a cut free month the admin gave back. The database writes
it itself (triggers in 0098), so it is also there when somebody changes the row by hand.

`everyones_wait`: when the wait before a deletion last started over for everyone, in one row, as
plans came on again or a backup was restored (ava/plans/everyones_wait.py).
"""

from enum import StrEnum

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Column,
    Date,
    DateTime,
    Enum,
    ForeignKey,
    Integer,
    String,
    Table,
    Uuid,
)

from ava.database.schema import metadata, stored_values


class UnpaidNote(StrEnum):
    """One thing the deletion job remembers about an unpaid person."""

    WARNING_OWED = "warning_owed"  # since when a warning is due and hasn't reached them
    TOLD_NO_WARNING = "told_no_warning"  # the admin knows that no warning reached them
    TOLD_PAUSED = "told_paused"  # the admin knows that a pause at their request keeps them
    TOLD_PROOF = "told_proof"  # the admin knows that a proof waiting for them keeps them
    TOLD_ODD_DATES = "told_odd_dates"  # the admin knows that their dates can't be right
    TOLD_FAILED = "told_failed"  # the admin knows that an error keeps them
    TOLD_WOULD_DELETE = "told_would_delete"  # the admin knows: due, but the switch is off


deletion_days_told = Table(
    "deletion_days_told",
    metadata,
    Column(
        "user_id",
        Uuid,
        ForeignKey("users.user_id", ondelete="CASCADE"),
        primary_key=True,
    ),
    Column("named_day", Date, primary_key=True),  # the deletion day they were told
    # The first time it was named, for the same restarted_at.
    Column("told_at", DateTime(timezone=True), nullable=False),
    # When the last warning named it; None: only replies to something they wrote did.
    Column("last_warning_at", DateTime(timezone=True), nullable=True),
    # When the wait had last started over as the text was written (unpaid_decision.py:
    # UnpaidFacts.restarted_at): only a text that knew of it counts (bugs 266, 283).
    Column("restarted_at", DateTime(timezone=True), nullable=True),
)

unpaid_notes = Table(
    "unpaid_notes",
    metadata,
    Column(
        "user_id",
        Uuid,
        ForeignKey("users.user_id", ondelete="CASCADE"),
        primary_key=True,
    ),
    Column(
        "note",
        Enum(
            UnpaidNote,
            name="unpaid_note",
            native_enum=False,
            create_constraint=True,
            length=20,
            values_callable=stored_values,
        ),
        primary_key=True,
    ),
    Column("ends_on", Date, primary_key=True),  # the last day of the plan they didn't renew
    Column("noted_at", DateTime(timezone=True), nullable=False),
)

unpaid_deletion_counts = Table(
    "unpaid_deletion_counts",
    metadata,
    Column("day", Date, primary_key=True),  # UTC, as the day's cap on deletions counts
    Column("deleted", Integer, nullable=False),
    CheckConstraint("deleted > 0", name="unpaid_deletion_count"),
)

unpaid_holds_ended = Table(
    "unpaid_holds_ended",
    metadata,
    Column(
        "user_id",
        Uuid,
        ForeignKey("users.user_id", ondelete="CASCADE"),
        primary_key=True,
    ),
    Column("ended_at", DateTime(timezone=True), nullable=False),
)

everyones_wait = Table(
    "everyones_wait",
    metadata,
    # Always true: the key that keeps this to one row.
    Column("is_kept", Boolean, primary_key=True),
    Column("are_plans_off", Boolean, nullable=False),  # when last looked at
    # None: it never started over.
    Column("started_over_at", DateTime(timezone=True), nullable=True),
    # The database the row was written in: another than this one means it came from a backup.
    Column("written_in", String(40), nullable=False),
    CheckConstraint("is_kept", name="one_everyones_wait"),
)

kept_start_day = Table(
    "kept_start_day",
    metadata,
    # Always true: the key that keeps this to one row.
    Column("is_kept", Boolean, primary_key=True),
    Column("day", Date, nullable=True),  # None: no day the job could believe yet
    # The wrong day the setting held when the admin was told of it; None: nothing is wrong.
    Column("told_about", Date, nullable=True),
    CheckConstraint("is_kept", name="one_kept_start_day"),
)
