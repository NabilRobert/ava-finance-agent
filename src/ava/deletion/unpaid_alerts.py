"""What the admin hears about accounts frozen for not paying (D160), and hearing it once.

An account was deleted, or would have been but AVA_UNPAID_DELETION_ON is off, or stays past
its day: no warning reached the person, a proof waits for the admin, the account is paused at
the person's own request (D102), its dates can't be right, or an error stops the job there.
Each message names a tag from the id, as the other deletion alerts do, never who it is. All
but the first are sent once for each plan end: a note is written in the transaction that
sends, so a message that fails to go out is tried again the next day.
"""

import uuid
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import date, datetime
from typing import Final, Literal

from sqlalchemy import delete, select, tuple_
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine

from ava.content.unpaid_tables import UnpaidNote, unpaid_notes
from ava.payments.proof_alert import PAYMENTS_PAGE
from ava.people.shown_names import tag_of
from ava.plans.unpaid import FROZEN_FOR
from ava.plans.unpaid_decision import NOTICE, UnpaidDecision, UnpaidReason, UnpaidStep

type SendAlert = Callable[[str], None]


@dataclass(frozen=True)
class NotedAccount:
    """Whose note, and for which plan end: each thing is said once for the two together."""

    user_id: uuid.UUID
    ends_on: date  # the last day of the plan they didn't renew


@dataclass(frozen=True)
class CheckedAccount(NotedAccount):
    """An unpaid account and what the job may do with it today."""

    today: date  # the person's own day
    decision: UnpaidDecision


def deleted_alert(user_id: uuid.UUID, emptied_businesses: Sequence[uuid.UUID], waiting: int) -> str:
    """`waiting`: how many more are due and left for tomorrow by the day's cap."""
    text = (
        f"🗑 Yosan deleted a person ({tag_of(user_id)}): unpaid, frozen for {FROZEN_FOR.days} days"
        " and warned."
    )
    for business_id in emptied_businesses:
        text += f" The business {tag_of(business_id)} has no members left; its data stays."
    if waiting:
        text += f" {waiting} more unpaid accounts wait for tomorrow."
    return text


def would_delete_alert(user_id: uuid.UUID) -> str:
    return (
        f"⚠️ Yosan would have deleted a person ({tag_of(user_id)}) today: unpaid, frozen for"
        f" {FROZEN_FOR.days} days and warned. AVA_UNPAID_DELETION_ON is off, so nothing was"
        " deleted."
    )


def missing_list_key_alert(waiting: int) -> str:
    """Every run, as for blocked people (owner_jobs.py): it needs a hand on the server."""
    return (
        f"⚠️ Yosan kept {waiting} unpaid account(s) due for deletion: the deletions job has no"
        " AVA_MASTER_KEY for the free-month list, so they could come back to a second free"
        " month. Add it to the job's .env; they go next run."
    )


def no_warning_alert(user_id: uuid.UUID) -> str:
    return (
        f"⚠️ No warning has reached a person ({tag_of(user_id)}) whose account is unpaid, so it"
        f" stays frozen and isn't deleted. If one reaches them, it goes {NOTICE.days} days later."
    )


def paused_alert(user_id: uuid.UUID) -> str:
    return (
        f"⚠️ A person ({tag_of(user_id)}) is unpaid, but their account is paused at their own"
        " request, so Yosan doesn't delete it. Unfreeze it on the admin page to let the"
        " deletion go on, after a warning."
    )


def proof_alert(user_id: uuid.UUID) -> str:
    return (
        f"⚠️ A person ({tag_of(user_id)}) is unpaid past the day their account would be deleted,"
        f" and their payment still waits. Nothing is deleted until it is settled; check"
        f" {PAYMENTS_PAGE}."
    )


def odd_dates_alert(user_id: uuid.UUID) -> str:
    return (
        f"⚠️ A person ({tag_of(user_id)}) is unpaid, but their plan ended before the first free"
        " month did, which can't be right. Yosan doesn't delete the account; look at its dates."
    )


def failed_alert(user_id: uuid.UUID) -> str:
    return (
        f"⚠️ An error keeps Yosan from checking a person ({tag_of(user_id)}) for unpaid accounts to"
        " delete, or from deleting theirs. The others go on, and this one is tried again every"
        " day; the job's log has the kind of error."
    )


# The notes that stand for a message to the admin; the other one is the job's own.
type AdminNote = Literal[
    UnpaidNote.TOLD_WOULD_DELETE,
    UnpaidNote.TOLD_NO_WARNING,
    UnpaidNote.TOLD_PAUSED,
    UnpaidNote.TOLD_PROOF,
    UnpaidNote.TOLD_ODD_DATES,
    UnpaidNote.TOLD_FAILED,
]
ALERTS: Final[dict[AdminNote, Callable[[uuid.UUID], str]]] = {
    UnpaidNote.TOLD_WOULD_DELETE: would_delete_alert,
    UnpaidNote.TOLD_NO_WARNING: no_warning_alert,
    UnpaidNote.TOLD_PAUSED: paused_alert,
    UnpaidNote.TOLD_PROOF: proof_alert,
    UnpaidNote.TOLD_ODD_DATES: odd_dates_alert,
    UnpaidNote.TOLD_FAILED: failed_alert,
}
HOLD_NOTES: Final[dict[UnpaidReason, AdminNote]] = {
    UnpaidReason.PAUSED_AT_REQUEST: UnpaidNote.TOLD_PAUSED,
    UnpaidReason.PROOF_WAITING: UnpaidNote.TOLD_PROOF,
    UnpaidReason.ODD_DATES: UnpaidNote.TOLD_ODD_DATES,
}


async def tell_would_delete(
    owner_engine: AsyncEngine, due: Sequence[CheckedAccount], now: datetime, send: SendAlert
) -> None:
    for account in due:
        await tell_once(owner_engine, account, UnpaidNote.TOLD_WOULD_DELETE, now, send)


async def tell_what_holds(
    owner_engine: AsyncEngine,
    checked: Sequence[CheckedAccount],
    now: datetime,
    is_deletion_on: bool,
    send: SendAlert,
) -> None:
    """The accounts past their day that stay, each told once."""
    owed = [each for each in checked if is_warning_wanted(each.decision, is_deletion_on)]
    async with owner_engine.begin() as connection:
        await _keep_owed_warnings(connection, owed, now)
        unreached = await _owed_for_too_long(connection, now)
    for account in checked:
        if account.user_id in unreached:
            await tell_once(owner_engine, account, UnpaidNote.TOLD_NO_WARNING, now, send)
        held_from = account.decision.held_from
        if held_from is not None and account.today >= held_from:
            note = HOLD_NOTES[account.decision.reason]
            await tell_once(owner_engine, account, note, now, send)


def is_warning_wanted(decision: UnpaidDecision, is_deletion_on: bool) -> bool:
    """While the deletion is switched off, the first warning goes out but no second one: it
    would name day after day on which nothing happens."""
    if decision.step != UnpaidStep.WARN:
        return False
    return is_deletion_on or decision.reason != UnpaidReason.WARNING_TOO_OLD


async def _keep_owed_warnings(
    connection: AsyncConnection, owed: Sequence[CheckedAccount], now: datetime
) -> None:
    """Since when each warning is owed. Everyone else's is forgotten: it reached them, they
    paid, or a proof waits."""
    still_owed = [(each.user_id, each.ends_on) for each in owed]
    is_owed_note = unpaid_notes.c.note == UnpaidNote.WARNING_OWED
    whose = tuple_(unpaid_notes.c.user_id, unpaid_notes.c.ends_on)
    await connection.execute(delete(unpaid_notes).where(is_owed_note, whose.not_in(still_owed)))
    for account in owed:
        await _note(connection, account, UnpaidNote.WARNING_OWED, now)


async def _owed_for_too_long(connection: AsyncConnection, now: datetime) -> set[uuid.UUID]:
    """Whose warning was due a whole NOTICE ago: the day it would have named has come."""
    rows = await connection.execute(
        select(unpaid_notes.c.user_id, unpaid_notes.c.noted_at).where(
            unpaid_notes.c.note == UnpaidNote.WARNING_OWED
        )
    )
    # By day, not by hour: the job never starts at quite the same second.
    return {row.user_id for row in rows if now.date() - row.noted_at.date() >= NOTICE}


async def tell_once(
    owner_engine: AsyncEngine,
    account: NotedAccount,
    note: AdminNote,
    now: datetime,
    send: SendAlert,
) -> None:
    """Sends the note's message, unless it was sent before for the same plan end."""
    async with owner_engine.begin() as connection:
        if await _note(connection, account, note, now):
            send(ALERTS[note](account.user_id))


async def _note(
    connection: AsyncConnection, account: NotedAccount, note: UnpaidNote, now: datetime
) -> bool:
    """Writes the note; False when it was there already."""
    written = await connection.scalar(
        insert(unpaid_notes)
        .values(user_id=account.user_id, note=note, ends_on=account.ends_on, noted_at=now)
        .on_conflict_do_nothing()
        .returning(unpaid_notes.c.user_id)
    )
    return written is not None
