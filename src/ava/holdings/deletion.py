"""Deleting a person's holdings, and only those (D57, AS18): asked for, kept 3 days with an
undo and a reminder the day before, then deleted by the owner job.

- `request_deletion` starts (or starts again) the 3-day grace; `cancel_deletion` is Undo.
- `what_goes` gives the explanation's own numbers: how many holdings, since when.
- `purge_due_holdings` is the owner job's part (`ava purge-deletions`): only the owner's
  login deletes, within the same cap of 2 a day as deleting people (rule 8), with an admin
  alert each time. The holdings, their amounts, drafts and the person's own kinds (D61)
  go; the person and their entries stay. The row keeps when, so the deletion list can say
  it (src/ava/deletion/restore_list.py).
- `due_reminders` and `mark_reminded` serve the bot's reminder the day before, and
  `owed_deletion_reminder` and `mark_deletion_told` WhatsApp's, with the next reply (D119).
"""

import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import ColumnElement, and_, delete, func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine

from ava.content.asset_tables import (
    custom_holding_kinds,
    holding_deletions,
    holding_drafts,
    holdings,
    kind_liquidity,
)
from ava.content.tables import users
from ava.deletion.owners import GRACE_PERIOD, MAX_DELETIONS_PER_DAY
from ava.metadata.tables import deletions
from ava.offered_languages import handed_out_language

REMIND_BEFORE = timedelta(days=1)  # the reminder goes the day before (D57, step 5)
OnHoldingsDeleted = Callable[[uuid.UUID, int], None]  # the person, and how many still wait


async def request_deletion(
    connection: AsyncConnection, user_id: uuid.UUID, now: datetime
) -> datetime:
    """Starts the grace, or starts it over; returns when the holdings will be deleted."""
    delete_after = now + GRACE_PERIOD
    fresh = {
        "requested_at": now,
        "delete_after": delete_after,
        "reminded_at": None,
        "deleted_at": None,
    }
    await connection.execute(
        insert(holding_deletions)
        .values(user_id=user_id, **fresh)
        .on_conflict_do_update(index_elements=[holding_deletions.c.user_id], set_=fresh)
    )
    return delete_after


async def cancel_deletion(connection: AsyncConnection, user_id: uuid.UUID) -> bool:
    """Undo, until the owner job has run: True when there was a deletion waiting."""
    cancelled = await connection.execute(
        delete(holding_deletions)
        .where(holding_deletions.c.user_id == user_id, holding_deletions.c.deleted_at.is_(None))
        .returning(holding_deletions.c.user_id)
    )
    return cancelled.first() is not None


async def pending_until(connection: AsyncConnection, user_id: uuid.UUID) -> datetime | None:
    return await connection.scalar(
        select(holding_deletions.c.delete_after).where(
            holding_deletions.c.user_id == user_id, holding_deletions.c.deleted_at.is_(None)
        )
    )


@dataclass(frozen=True)
class WhatGoes:
    count: int
    since: date | None  # when the first was added


async def what_goes(connection: AsyncConnection, user_id: uuid.UUID) -> WhatGoes:
    """The explanation's own numbers (step 1). The caller scopes the connection to the person."""
    row = (
        await connection.execute(
            select(func.count(), func.min(holdings.c.added_on)).where(holdings.c.user_id == user_id)
        )
    ).one()
    return WhatGoes(int(row[0]), row[1])


def _start_of(day: date, now: datetime) -> datetime:
    return datetime.combine(day, time.min, tzinfo=now.tzinfo)


async def _room_today(connection: AsyncConnection, now: datetime) -> int:
    """The day's cap, shared with deleting people: what's left of it."""
    start = _start_of(now.date(), now)
    people = await connection.scalar(
        select(func.count()).select_from(deletions).where(deletions.c.deleted_at >= start)
    )
    holdings_done = await connection.scalar(
        select(func.count())
        .select_from(holding_deletions)
        .where(holding_deletions.c.deleted_at >= start)
    )
    return max(0, MAX_DELETIONS_PER_DAY - (people or 0) - (holdings_done or 0))


async def _due(connection: AsyncConnection, now: datetime) -> list[uuid.UUID]:
    rows = await connection.scalars(
        select(holding_deletions.c.user_id)
        .where(holding_deletions.c.deleted_at.is_(None), holding_deletions.c.delete_after <= now)
        .order_by(holding_deletions.c.delete_after)
    )
    return list(rows.all())


async def _lock_if_still_due(
    connection: AsyncConnection, user_id: uuid.UUID, now: datetime
) -> bool:
    """Locks the person's deletion row if it's still waiting and due. An Undo (or a new
    request starting the grace over) between `_due` and here leaves nothing to lock, and an
    Undo after it waits for the lock, then finds the deletion done: "too late", not
    "cancelled" over holdings already gone."""
    locked = await connection.scalar(
        select(holding_deletions.c.user_id)
        .where(
            holding_deletions.c.user_id == user_id,
            holding_deletions.c.deleted_at.is_(None),
            holding_deletions.c.delete_after <= now,
        )
        .with_for_update()
    )
    return locked is not None


async def delete_holdings_now(owner_engine: AsyncEngine, user_id: uuid.UUID, now: datetime) -> bool:
    """One person's holdings, amounts, drafts and own kinds (D61), in one transaction; the
    person stays. The kinds go after the holdings, which link to them. False when the
    deletion was undone or started over meanwhile, so nothing was deleted."""
    async with owner_engine.begin() as connection:
        if not await _lock_if_still_due(connection, user_id, now):
            return False
        await connection.execute(delete(holding_drafts).where(holding_drafts.c.user_id == user_id))
        await connection.execute(
            delete(holdings).where(holdings.c.user_id == user_id)
        )  # amounts cascade
        await connection.execute(
            delete(custom_holding_kinds).where(custom_holding_kinds.c.user_id == user_id)
        )
        await connection.execute(delete(kind_liquidity).where(kind_liquidity.c.user_id == user_id))
        await connection.execute(
            update(holding_deletions)
            .where(holding_deletions.c.user_id == user_id)
            .values(deleted_at=now)
        )
    return True


async def purge_due_holdings(
    owner_engine: AsyncEngine, now: datetime, on_deleted: OnHoldingsDeleted | None = None
) -> list[uuid.UUID]:
    """Deletes the holdings whose grace is over, oldest first, within what's left of the cap."""
    async with owner_engine.connect() as connection:
        room = await _room_today(connection, now)
        due = await _due(connection, now)
    still_due = len(due) - len(due[:room])
    deleted: list[uuid.UUID] = []
    for user_id in due[:room]:
        if not await delete_holdings_now(owner_engine, user_id, now):
            continue  # undone or started over since the list was read
        deleted.append(user_id)
        if on_deleted is not None:
            on_deleted(user_id, still_due)
    return deleted


@dataclass(frozen=True)
class DueReminder:
    user_id: uuid.UUID
    telegram_user_id: int
    language: str | None  # Telegram's language for them, kept for messages they didn't start
    delete_on: date  # on their own clock


def _is_due_a_reminder(now: datetime) -> ColumnElement[bool]:
    """Still waiting, due within a day (or past it, until the owner job runs), not told."""
    return and_(
        holding_deletions.c.deleted_at.is_(None),
        holding_deletions.c.reminded_at.is_(None),
        holding_deletions.c.delete_after <= now + REMIND_BEFORE,
    )


def _day_there(moment: datetime, time_zone: str | None) -> date:
    """The day `moment` falls on for the person; UTC while they have no time zone."""
    return moment.astimezone(ZoneInfo(time_zone or "UTC")).date()


async def due_reminders(connection: AsyncConnection, now: datetime) -> list[DueReminder]:
    """Each deletion due within a day and not yet reminded, for someone on Telegram."""
    rows = await connection.execute(
        select(
            holding_deletions.c.user_id,
            users.c.telegram_user_id,
            handed_out_language(),
            users.c.time_zone,
            holding_deletions.c.delete_after,
        )
        .join(users, users.c.user_id == holding_deletions.c.user_id)
        .where(_is_due_a_reminder(now), users.c.telegram_user_id.is_not(None))
    )
    return [
        DueReminder(
            row.user_id,
            int(row.telegram_user_id),
            row.language,
            _day_there(row.delete_after, row.time_zone),
        )
        for row in rows.all()
    ]


async def mark_reminded(connection: AsyncConnection, user_id: uuid.UUID, now: datetime) -> None:
    await connection.execute(
        update(holding_deletions)
        .where(holding_deletions.c.user_id == user_id)
        .values(reminded_at=now)
    )


@dataclass(frozen=True)
class OwedReminder:
    """The reminder a WhatsApp-only person gets with their next reply."""

    delete_after: datetime  # which deletion it tells of
    delete_on: date  # on their own clock


async def owed_deletion_reminder(
    connection: AsyncConnection, user_id: uuid.UUID, now: datetime
) -> OwedReminder | None:
    """None when no deletion is a day away, or it was told. Asked only for someone without
    Telegram, as every notice here is (whatsapp/reply.py): the bot reminds the others."""
    row = (
        await connection.execute(
            select(holding_deletions.c.delete_after, users.c.time_zone)
            .join(users, users.c.user_id == holding_deletions.c.user_id)
            .where(holding_deletions.c.user_id == user_id, _is_due_a_reminder(now))
        )
    ).first()
    if row is None:
        return None
    return OwedReminder(row.delete_after, _day_there(row.delete_after, row.time_zone))


async def mark_deletion_told(
    connection: AsyncConnection, user_id: uuid.UUID, delete_after: datetime, now: datetime
) -> None:
    """Marks the deletion told of. One undone and asked again since is another deletion,
    with another time, and stays owed."""
    await connection.execute(
        update(holding_deletions)
        .where(
            holding_deletions.c.user_id == user_id,
            holding_deletions.c.delete_after == delete_after,
        )
        .values(reminded_at=now)
    )
