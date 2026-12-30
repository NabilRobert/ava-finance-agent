"""What Yosan keeps about accounts frozen for not paying (D160, migration 0098).

`deletion_days_told`: each deletion day that reached a person while frozen, in the last
warning or in a reply. Nobody is deleted without one (ava/plans/unpaid_decision.py).

`unpaid_notes`: what the deletion job remembers about a person, so the admin hears each thing
once for each plan end.

Both go with their person (the foreign keys cascade). They hold no entry, so no row security,
and they aren't exported: they say only what Yosan told them.

`unpaid_deletion_counts`: how many were deleted for not paying, a number per day and nobody's
id, so those deletions have a daily cap of their own.
"""

from enum import StrEnum

from sqlalchemy import (
    CheckConstraint,
    Column,
    Date,
    DateTime,
    Enum,
    ForeignKey,
    Integer,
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
    Column("told_at", DateTime(timezone=True), nullable=False),  # the first time it was named
    # When the last warning named it; None: only replies to something they wrote did.
    Column("last_warning_at", DateTime(timezone=True), nullable=True),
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
