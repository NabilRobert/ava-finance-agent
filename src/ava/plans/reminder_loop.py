"""Ava's loop that writes the plan reminders down once they are owed (D137).

It runs inside Yosan's API for as long as it runs (src/ava/api/app.py), every 10 minutes,
so a reminder owed from 08:00 is written by 08:10 on the person's clock. With plans off
(PLANS_START_ON unset) there is no loop. A failed round is logged and the next one tries
again; a row is written once, so two of Ava's processes running it at once write nothing
twice. The chats and the web read the rows on their own (reminder_reads.py).
"""

import asyncio
import logging
from collections.abc import AsyncGenerator, Awaitable, Callable
from contextlib import asynccontextmanager, suppress
from datetime import UTC, date, datetime
from typing import Final

from sqlalchemy.ext.asyncio import AsyncEngine

from ava.plans.reminders import write_owed_reminders

log: Final = logging.getLogger("ava.plans.reminder_loop")
REMINDER_CHECK_SECONDS: Final = 600


async def write_reminders_now(engine: AsyncEngine, starts_on: date, now: datetime) -> None:
    """One round; a failure is logged, never raised, so the loop goes on."""
    try:
        async with engine.begin() as connection:
            written = await write_owed_reminders(connection, now, starts_on)
    except Exception:
        log.exception("writing the plan reminders failed; trying again later")
        return
    if written:
        log.info("plan_reminders_owed count=%d", written)


async def run_plan_reminders(
    engine: AsyncEngine,
    starts_on: date,
    sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
) -> None:
    """Forever, one round every REMINDER_CHECK_SECONDS."""
    while True:
        await write_reminders_now(engine, starts_on, datetime.now(UTC))
        await sleep(REMINDER_CHECK_SECONDS)


@asynccontextmanager
async def reminders_running(engine: AsyncEngine, starts_on: date | None) -> AsyncGenerator[None]:
    """The loop for as long as Yosan's API runs; none while plans are off."""
    if starts_on is None:
        yield
        return
    loop = asyncio.create_task(run_plan_reminders(engine, starts_on))
    try:
        yield
    finally:
        loop.cancel()
        with suppress(asyncio.CancelledError):
            await loop
