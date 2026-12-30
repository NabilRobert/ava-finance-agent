"""Reading, checking and saving a person's Yosan username (D144), for every way in.

The web, Telegram and WhatsApp all come through here, so the rules (usernames.py) and the
limit are applied on Ava, never only on a page. A save locks the person's row first, so
two saves of theirs at once count the change limit one after the other; two people taking
one name at once meet the unique index, and the second is told "taken" with a free
suggestion, never an error. A suggestion is worked out when it is shown and never saved.
"""

import uuid
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Final, Literal
from zoneinfo import ZoneInfo

from sqlalchemy import func, insert, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.content.tables import users
from ava.content.username_tables import username_changes
from ava.metadata.vocabulary import ApprovalStatus
from ava.people.default_zone import DEFAULT_TIME_ZONE
from ava.people.usernames import MAX_LENGTH, UsernameProblem, typed_username, username_problem

CHANGES_ALLOWED: Final = 3  # changes of a set username ...
CHANGE_WINDOW: Final = timedelta(days=30)  # ... in any 30 days
FALLBACK_START: Final = "orang"  # "person": for someone with no Telegram name that fits
FIRST_NUMBER: Final = 2  # citra is taken: citra2, then citra3 ...

type SaveOutcome = Literal["set", "same", "already_set", "taken", "invalid", "change_limit"]
type CheckOutcome = Literal["free", "own", "taken", "invalid"]


@dataclass(frozen=True)
class UsernameState:
    username: str | None  # None: not set yet
    changes_left: int  # of CHANGES_ALLOWED in the last 30 days; all of them before the first
    next_change_on: date | None  # when one comes back; None while some are left


@dataclass(frozen=True)
class Checked:
    outcome: CheckOutcome
    problem: UsernameProblem | None  # for invalid
    suggestion: str | None  # a free one, for taken and invalid


@dataclass(frozen=True)
class Saved:
    outcome: SaveOutcome
    username: str | None  # the one they have now
    problem: UsernameProblem | None  # for invalid
    suggestion: str | None  # a free one, for taken and invalid
    next_change_on: date | None  # for change_limit


@dataclass(frozen=True)
class UsernameNeed:
    username: str | None  # None: not set yet
    is_needed: bool  # the web asks for one before the app opens


async def username_need(connection: AsyncConnection, user_id: uuid.UUID) -> UsernameNeed:
    """Asked of someone let in and not frozen (a frozen person couldn't save one) who has none."""
    row = (
        await connection.execute(
            select(users.c.yosan_username, users.c.approval_status, users.c.frozen_at).where(
                users.c.user_id == user_id
            )
        )
    ).one()
    is_needed = (
        row.yosan_username is None
        and row.approval_status == ApprovalStatus.APPROVED
        and row.frozen_at is None
    )
    return UsernameNeed(row.yosan_username, is_needed)


async def username_state(
    connection: AsyncConnection, user_id: uuid.UUID, now: datetime
) -> UsernameState:
    row = (
        await connection.execute(
            select(users.c.yosan_username, users.c.time_zone).where(users.c.user_id == user_id)
        )
    ).one()
    recent = await _recent_changes(connection, user_id, now)
    left = max(CHANGES_ALLOWED - len(recent), 0)
    if left > 0:
        return UsernameState(row.yosan_username, left, None)
    # The day on the person's own clock, as their reminders count days: a change at 03:00
    # WIB is the evening before in UTC.
    zone = ZoneInfo(row.time_zone or DEFAULT_TIME_ZONE)
    next_on = (recent[0] + CHANGE_WINDOW).astimezone(zone).date()
    return UsernameState(row.yosan_username, left, next_on)


async def check_username(connection: AsyncConnection, user_id: uuid.UUID, typed: str) -> Checked:
    """Whether `typed` could be theirs now; nothing is kept."""
    username = typed_username(typed)
    problem = username_problem(username)
    if problem is not None:
        return Checked("invalid", problem, await suggested_username(connection, user_id))
    holder = await _holder_of(connection, username)
    if holder is None:
        return Checked("free", None, None)
    if holder == user_id:
        return Checked("own", None, None)
    return Checked("taken", None, await suggested_username(connection, user_id, username))


async def save_username(
    connection: AsyncConnection,
    user_id: uuid.UUID,
    typed: str,
    now: datetime,
    *,
    only_if_unset: bool = False,
) -> Saved:
    """Sets it, within `connection`'s transaction. `only_if_unset`: an old Telegram button,
    which must neither change a set one nor use up a change."""
    username = typed_username(typed)
    current = await _locked_current(connection, user_id)
    problem = username_problem(username)
    if problem is not None:
        suggestion = await suggested_username(connection, user_id)
        return Saved("invalid", current, problem, suggestion, None)
    if current == username:
        return Saved("same", current, None, None, None)
    if current is not None and only_if_unset:
        return Saved("already_set", current, None, None, None)
    if current is not None:
        state = await username_state(connection, user_id, now)
        if state.changes_left == 0:
            return Saved("change_limit", current, None, None, state.next_change_on)
    return await _write(connection, user_id, username, current, now)


async def suggested_username(
    connection: AsyncConnection, user_id: uuid.UUID, wanted: str | None = None
) -> str:
    """A free username to offer: `wanted` (taken) with a number, else their Telegram
    @username if it fits, else letters of their Telegram name, else "orang"; each with the
    first number that makes it free."""
    start = wanted or await _start_for(connection, user_id)
    looked_for = start
    taken = await _taken_starting_with(connection, looked_for)
    if start not in taken and wanted is None:
        return start
    number = FIRST_NUMBER
    while True:
        ending = str(number)
        cut = start[: MAX_LENGTH - len(ending)]
        # A start near MAX_LENGTH is cut to make room for the number: the taken names to
        # avoid then begin with the cut start, so look again for those.
        if not cut.startswith(looked_for):
            looked_for = cut
            taken = await _taken_starting_with(connection, looked_for)
        candidate = cut + ending
        if candidate not in taken:  # digits keep a valid start valid: refusals skip them
            return candidate
        number += 1


async def _start_for(connection: AsyncConnection, user_id: uuid.UUID) -> str:
    row = (
        await connection.execute(
            select(users.c.username, users.c.display_name).where(users.c.user_id == user_id)
        )
    ).one()
    for source in (row.username, row.display_name):
        start = _letters_of(source)
        if start is not None:
            return start
    return FALLBACK_START


def _letters_of(name: str | None) -> str | None:
    """A username from a Telegram @username or name, when one fits; None when none does."""
    if name is None:
        return None
    kept = "".join(
        character
        for character in typed_username(name)
        if character.isascii() and (character.isalnum() or character in "._")
    )[:MAX_LENGTH]
    return kept if username_problem(kept) is None else None


async def _taken_starting_with(connection: AsyncConnection, start: str) -> set[str]:
    rows = await connection.scalars(
        select(users.c.yosan_username).where(
            func.lower(users.c.yosan_username).startswith(start, autoescape=True)
        )
    )
    return {name for name in rows if name is not None}


async def _holder_of(connection: AsyncConnection, username: str) -> uuid.UUID | None:
    return await connection.scalar(
        select(users.c.user_id).where(func.lower(users.c.yosan_username) == username)
    )


async def has_username(connection: AsyncConnection, user_id: uuid.UUID) -> bool:
    """Whether they have one, held until this transaction ends, as a save holds it."""
    return await _locked_current(connection, user_id) is not None


async def _locked_current(connection: AsyncConnection, user_id: uuid.UUID) -> str | None:
    return await connection.scalar(
        select(users.c.yosan_username).where(users.c.user_id == user_id).with_for_update()
    )


async def _recent_changes(
    connection: AsyncConnection, user_id: uuid.UUID, now: datetime
) -> list[datetime]:
    rows = await connection.scalars(
        select(username_changes.c.changed_at)
        .where(
            username_changes.c.user_id == user_id,
            username_changes.c.changed_at > now - CHANGE_WINDOW,
        )
        .order_by(username_changes.c.changed_at)
    )
    return list(rows)


async def _write(
    connection: AsyncConnection,
    user_id: uuid.UUID,
    username: str,
    current: str | None,
    now: datetime,
) -> Saved:
    try:
        async with connection.begin_nested():  # a savepoint: a clash mustn't end the transaction
            await connection.execute(
                update(users).where(users.c.user_id == user_id).values(yosan_username=username)
            )
    except IntegrityError:
        suggestion = await suggested_username(connection, user_id, username)
        return Saved("taken", current, None, suggestion, None)
    if current is not None:  # the first one isn't a change
        await connection.execute(insert(username_changes).values(user_id=user_id, changed_at=now))
    return Saved("set", username, None, None, None)
