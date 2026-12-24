"""The loop that drains the sheet queue (design, section 3), started in Yosan's API process,
and the price refresh's spread that fills it.

- One loop across every process: it holds a Postgres advisory lock on its own connection.
- It takes due rows from `sheet_updates`, oldest first, and runs `update_sheet` for each.
- It paces itself under Google's limit: every call to Google waits its turn in a sliding
  window, and a busy answer (429) holds every call for a minute, as the quota is shared.
- Plain asyncio, not APScheduler or cron (design, section 3). Clock and sleep are passed
  in, so the tests run a minute of pacing instantly.
"""

import asyncio
import logging
import uuid
from collections import deque
from collections.abc import AsyncGenerator, Awaitable, Callable, Sequence
from contextlib import asynccontextmanager, suppress
from dataclasses import replace
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine

from ava.content.sheet_tables import sheet_updates
from ava.metadata.vocabulary import OwnerKind
from ava.people.freezing import not_frozen
from ava.request.gates import not_pending
from ava.sheet.changed_tabs import Render
from ava.sheet.due import make_due, postpone
from ava.sheet.google import SheetsClient, SheetsError, SheetsErrorKind, Spreadsheet, Tab
from ava.sheet.google_json import Request
from ava.sheet.render import render_parts
from ava.sheet.services import SheetServices
from ava.sheet.update import update_sheet

type Clock = Callable[[], datetime]
type Sleep = Callable[[float], Awaitable[None]]

# Yosan's own, under Google's 60 writes and 60 reads a minute per user (design, section 3):
# the connect checks and Perbarui sekarang share that quota.
CALLS_PER_MINUTE = 50
WINDOW_SECONDS = 60.0
BUSY_PAUSE_SECONDS = 60.0  # design, section 3: a 429 holds the whole loop for a minute
IDLE_SECONDS = 5.0  # nothing due: look again after this
RESTART_SECONDS = 30.0  # after a database error: long enough for Postgres to come back
LOCK_RETRY_SECONDS = 60.0  # another process has the loop: check again after this
DUE_BATCH = 50  # rows taken per look; the pacing, not this, sets the speed
# Any fixed number unique to this loop among Yosan's advisory locks.
QUEUE_LOCK_KEY = 0x594F_5341_4E53_4831  # "YOSANSH1" in ASCII
REFRESH_PER_MINUTE = 40  # a price refresh leaves 10 a minute for saves
REFRESH_SPACING = timedelta(minutes=1) / REFRESH_PER_MINUTE
UNEXPECTED = "unexpected"  # last_error for a failure that isn't Google's answer

log = logging.getLogger(__name__)


class Pacer:
    """At most `limit` calls in any WINDOW_SECONDS, and none while held after a busy answer."""

    def __init__(self, limit: int, clock: Clock, sleep: Sleep) -> None:
        self._limit = limit
        self._clock = clock
        self._sleep = sleep
        self._sent: deque[float] = deque()
        self._held_until = 0.0

    def _seconds(self) -> float:
        return self._clock().timestamp()

    def _wait_needed(self, now: float) -> float:
        while self._sent and self._sent[0] <= now - WINDOW_SECONDS:
            self._sent.popleft()
        wait = self._held_until - now
        if len(self._sent) >= self._limit:
            wait = max(wait, self._sent[0] + WINDOW_SECONDS - now)
        return wait

    async def wait_turn(self) -> None:
        while (wait := self._wait_needed(self._seconds())) > 0:
            await self._sleep(wait)
        self._sent.append(self._seconds())

    def hold(self) -> None:
        self._held_until = self._seconds() + BUSY_PAUSE_SECONDS


class PacedSheets:
    """A SheetsClient whose every call waits its turn: reads and writes have their own quota."""

    def __init__(self, sheets: SheetsClient, clock: Clock, sleep: Sleep) -> None:
        self._sheets = sheets
        self._reads = Pacer(CALLS_PER_MINUTE, clock, sleep)
        self._writes = Pacer(CALLS_PER_MINUTE, clock, sleep)

    @property
    def address(self) -> str:
        return self._sheets.address

    async def _paced[T](self, pacer: Pacer, call: Callable[[], Awaitable[T]]) -> T:
        await pacer.wait_turn()
        try:
            return await call()
        except SheetsError as error:
            if error.kind == SheetsErrorKind.BUSY:
                self._reads.hold()
                self._writes.hold()
            raise

    async def read_spreadsheet(self, sheet_id: str) -> Spreadsheet:
        return await self._paced(self._reads, lambda: self._sheets.read_spreadsheet(sheet_id))

    async def read_values(self, sheet_id: str, cell_range: str) -> list[list[object]]:
        return await self._paced(
            self._reads, lambda: self._sheets.read_values(sheet_id, cell_range)
        )

    async def copy_tab(self, from_sheet_id: str, tab_id: int, to_sheet_id: str) -> Tab:
        return await self._paced(
            self._writes, lambda: self._sheets.copy_tab(from_sheet_id, tab_id, to_sheet_id)
        )

    async def batch_update(self, sheet_id: str, requests: Sequence[Request]) -> None:
        await self._paced(self._writes, lambda: self._sheets.batch_update(sheet_id, requests))


async def _due_now(engine: AsyncEngine, now: datetime) -> list[uuid.UUID]:
    async with engine.connect() as connection:
        found = await connection.execute(
            select(sheet_updates.c.user_id)
            # A frozen person's sheet waits, still due, until Unfreeze (D102).
            .where(sheet_updates.c.due_at <= now, not_frozen(sheet_updates.c.user_id))
            .order_by(sheet_updates.c.due_at)
            .limit(DUE_BATCH)
        )
        return list(found.scalars())


async def _update_one(
    engine: AsyncEngine, services: SheetServices, user_id: uuid.UUID, render: Render, clock: Clock
) -> bool:
    """True once the row is dealt with: updated, or put off after a failure."""
    try:
        await update_sheet(engine, services, user_id, clock(), render)
    except Exception as error:  # one person's failure mustn't stop everyone else's
        # The type only: a message could quote a cell or the sheet's id.
        log.error("sheet update failed: %s", type(error).__name__)
        return await _postpone_after_failure(engine, user_id, clock)
    return True


async def _postpone_after_failure(engine: AsyncEngine, user_id: uuid.UUID, clock: Clock) -> bool:
    """The row put off. If even that fails, it's logged and the row stays due: an error
    escaping here would end the loop for everyone until Yosan's API restarts."""
    try:
        async with engine.begin() as connection:
            await postpone(connection, user_id, clock(), UNEXPECTED)
    except Exception as error:
        log.error("sheet update not put off: %s", type(error).__name__)
        return False
    return True


async def drain_due(
    engine: AsyncEngine, services: SheetServices, render: Render, clock: Clock
) -> int:
    """One look at the queue: every row due now updated. Returns how many were dealt with,
    so a row that can neither be updated nor put off doesn't keep the loop from idling."""
    due = await _due_now(engine, clock())
    dealt_with = 0
    for user_id in due:
        if await _update_one(engine, services, user_id, render, clock):
            dealt_with += 1
    return dealt_with


async def _wait_for_lock(connection: AsyncConnection, sleep: Sleep) -> None:
    # Each try ends its transaction, so a loop waiting for hours holds no snapshot open.
    while not await connection.scalar(select(func.pg_try_advisory_lock(QUEUE_LOCK_KEY))):
        await connection.commit()
        await sleep(LOCK_RETRY_SECONDS)
    await connection.commit()


async def run_sheet_queue(
    engine: AsyncEngine, services: SheetServices, render: Render, clock: Clock, sleep: Sleep
) -> None:
    """Runs until cancelled. A restart loses nothing: the queue is a table.

    A database error (Postgres restarting, a dropped connection) starts the loop again,
    lock first, rather than ending it until the API restarts. Taking the lock again keeps
    it to one loop: a dropped lock connection has already let its lock go."""
    paced = replace(services, sheets=PacedSheets(services.sheets, clock, sleep))
    while True:
        try:
            await _drain_while_locked(engine, paced, render, clock, sleep)
        except (SQLAlchemyError, OSError):
            log.exception("sheet queue: database error, starting again in %s s", RESTART_SECONDS)
            await sleep(RESTART_SECONDS)


async def _drain_while_locked(
    engine: AsyncEngine, services: SheetServices, render: Render, clock: Clock, sleep: Sleep
) -> None:
    async with engine.connect() as lock_connection:
        await _wait_for_lock(lock_connection, sleep)
        try:
            while True:
                if not await drain_due(engine, services, render, clock):
                    await sleep(IDLE_SECONDS)
        finally:
            # The connection goes back to the pool, which wouldn't release a session lock.
            # A dead one has lost its lock already, so failing to unlock it is no matter.
            with suppress(SQLAlchemyError, OSError):
                await lock_connection.scalar(select(func.pg_advisory_unlock(QUEUE_LOCK_KEY)))
                await lock_connection.commit()


def _now() -> datetime:
    return datetime.now(UTC)


@asynccontextmanager
async def queue_running(
    engine: AsyncEngine, services: SheetServices | None
) -> AsyncGenerator[None]:
    """The loop for as long as Yosan's API runs (src/ava/api/app.py); none without a Google key."""
    if services is None:
        yield
        return
    loop = asyncio.create_task(run_sheet_queue(engine, services, render_parts, _now, asyncio.sleep))
    try:
        yield
    finally:
        loop.cancel()
        with suppress(asyncio.CancelledError):
            await loop


async def queue_refresh(connection: AsyncConnection, now: datetime) -> int:
    """After a price fetch, every connected sheet due, 40 a minute, so saves still get
    through. Returns how many were queued. `connected_sheet_people` (migration 0038) lists
    them past row-level security, ids only, so this is one query however many people; a
    person waiting to be deleted is left out."""
    person = func.connected_sheet_people().column_valued("person")
    people = await connection.execute(
        select(person).where(not_pending(OwnerKind.USER, person), not_frozen(person))
    )
    queued = 0
    for user_id in list(people.scalars()):
        await make_due(connection, user_id, now + queued * REFRESH_SPACING)
        queued += 1
    return queued
