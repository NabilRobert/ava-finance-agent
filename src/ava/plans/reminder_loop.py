"""Ava's loop that writes the plan reminders down once they are owed (D137), then sends
their emails and the approved ones (D138, plan_emails.py) while Resend is set up. The last
warnings before a deletion (D160, last_warning.py) are written in the same round.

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

from ava.plans.everyones_wait import note_restarts
from ava.plans.last_warning import write_last_warnings
from ava.plans.plan_emails import send_plan_emails
from ava.plans.plan_starts import write_plan_starts
from ava.plans.reminders import write_owed_reminders
from ava.signin.email_sender import EmailSender

log: Final = logging.getLogger("ava.plans.reminder_loop")
REMINDER_CHECK_SECONDS: Final = 600


async def write_reminders_now(engine: AsyncEngine, starts_on: date, now: datetime) -> None:
    """Writing the round's reminders; a failure is logged, never raised, so the loop goes on."""
    try:
        async with engine.begin() as connection:
            written = await write_owed_reminders(connection, now, starts_on)
            written += await write_plan_starts(connection, now, starts_on)
    except Exception:
        log.exception("writing the plan reminders failed; trying again later")
        return
    if written:
        log.info("plan_reminders_owed count=%d", written)


async def write_warnings_now(
    engine: AsyncEngine, starts_on: date, now: datetime, *, is_deletion_on: bool
) -> None:
    """Writing the last warnings, apart from the reminders so a failure of one never holds up
    the other; logged, never raised."""
    try:
        async with engine.begin() as connection:
            written = await write_last_warnings(
                connection, now, starts_on, is_deletion_on=is_deletion_on
            )
    except Exception:
        log.exception("writing the last warnings failed; trying again later")
        return
    if written:
        log.info("last_warnings_owed count=%d", written)


async def send_emails_now(
    engine: AsyncEngine, sender: EmailSender, starts_on: date, now: datetime
) -> None:
    """Sending the round's emails; a failure is logged, never raised."""
    try:
        sent = await send_plan_emails(engine, sender, starts_on, now)
    except Exception:
        log.exception("sending the plan emails failed; trying again later")
        return
    if sent:
        log.info("plan_emails_sent count=%d", sent)


async def run_plan_reminders(
    engine: AsyncEngine,
    starts_on: date,
    sender: EmailSender | None,
    *,
    is_deletion_on: bool,
    sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
) -> None:
    """Forever, one round every REMINDER_CHECK_SECONDS. `sender` None: Resend isn't set up,
    so no emails; the chats and the web still remind. `is_deletion_on` is
    AVA_UNPAID_DELETION_ON, for the last warnings."""
    while True:
        await write_reminders_now(engine, starts_on, datetime.now(UTC))
        await write_warnings_now(
            engine, starts_on, datetime.now(UTC), is_deletion_on=is_deletion_on
        )
        if sender is not None:
            await send_emails_now(engine, sender, starts_on, datetime.now(UTC))
        await sleep(REMINDER_CHECK_SECONDS)


async def note_restarts_now(engine: AsyncEngine, starts_on: date | None, now: datetime) -> None:
    """Whether plans came on again or a backup was restored, looked at as Yosan starts. A failure
    is logged, never raised, as the deletion job looks too before it decides anything."""
    try:
        async with engine.begin() as connection:
            await note_restarts(connection, starts_on, now)
    except Exception:
        log.exception("looking for a restore or plans on again failed; the deletion job looks too")


@asynccontextmanager
async def reminders_running(
    engine: AsyncEngine,
    starts_on: date | None,
    sender: EmailSender | None,
    *,
    is_deletion_on: bool,
) -> AsyncGenerator[None]:
    """The loop for as long as Yosan's API runs; none while plans are off."""
    await note_restarts_now(engine, starts_on, datetime.now(UTC))
    if starts_on is None:
        yield
        return
    loop = asyncio.create_task(
        run_plan_reminders(engine, starts_on, sender, is_deletion_on=is_deletion_on)
    )
    try:
        yield
    finally:
        loop.cancel()
        with suppress(asyncio.CancelledError):
            await loop
