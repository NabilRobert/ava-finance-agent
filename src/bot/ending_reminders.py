"""Telegram's plan reminders (D137, D138): a message when a plan ends in 3 days, on its last
day, and the day after the grace, sent by `run_ending_reminders` beside polling.

Every 10 minutes it asks Yosan for the reminders owed today (src/ava/plans/reminder_reads.py),
sends each in the person's kept language, and tells Yosan it went. Each is sent on its own,
so one person's failure never holds up the rest:
- Telegram can't reach the person for good (they blocked the bot): marked told too, so the
  bot doesn't try them again every round;
- Telegram is busy for now: left untold for the next round, on the same day only.
"""

import asyncio
import logging
from collections.abc import Awaitable, Callable
from typing import Final

from aiogram import Bot

from ava_client import AvaClient
from ava_client.plan_reminders import PlanReminders
from bot.delivery import Delivery, deliver
from bot.ending_lines import ending_text, kept_language
from bot.plan_messages import WEB_COMMAND

CHECK_EVERY_SECONDS: Final = 600
log: Final = logging.getLogger(__name__)


async def send_ending_reminders(bot: Bot, client: AvaClient) -> int:
    """A message for each reminder owed; how many reached Telegram."""
    reminders = PlanReminders(client)
    delivered = 0
    for due in await reminders.due_on_telegram():
        reminder = due["reminder"]
        language = kept_language(due["language"])
        text = ending_text(
            reminder["kind"], reminder["ends_on"], reminder["gratis_on"], language, WEB_COMMAND
        )
        outcome = await deliver(bot.send_message(due["telegram_user_id"], text), "a plan reminder")
        if outcome == Delivery.LATER:
            continue
        if outcome == Delivery.SENT:
            delivered += 1
        await reminders.told(due["user_id"], reminder)
    return delivered


async def run_ending_reminders(
    bot: Bot, client: AvaClient, sleep: Callable[[float], Awaitable[None]] = asyncio.sleep
) -> None:
    """Forever; a failed round is logged and the next one tries again."""
    while True:
        try:
            await send_ending_reminders(bot, client)
        except Exception:
            log.exception("sending the plan reminders failed; trying again later")
        await sleep(CHECK_EVERY_SECONDS)
