"""Telegram's plan reminders (D137, D138): a message when a plan ends in 3 days, on its last
day, and the day after the grace, sent by `run_ending_reminders` beside polling.

Every 10 minutes it asks Yosan for the reminders owed today (src/ava/plans/reminder_reads.py),
sends each in the person's kept language, and tells Yosan it went. Each is sent on its own,
so one person's failure never holds up the rest:
- Telegram can't reach the person for good (they blocked the bot): marked told too, so the
  bot doesn't try them again every round, but as not delivered: a last warning before a
  deletion (D160) then doesn't count;
- the network or Telegram's server failed for this one send: it stays owed, and the round
  goes on to the next person;
- Telegram says to slow down, or refuses the bot itself (its token revoked): the round stops
  there, nobody is marked, and the rest stay owed for the next round, on the same day only
  (bot/delivery.py: ENDS_ROUND).
When the free month ends every earlier user is owed one at 08:00, so a round can be a bulk
send: it waits tell-terms' SECONDS_BETWEEN_SENDS between messages, as that run does.
"""

import asyncio
import logging
from collections.abc import Awaitable, Callable
from typing import Final

from aiogram import Bot

from ava_client import AvaClient
from ava_client.plan_reminders import PlanReminders
from bot.delivery import ENDS_ROUND, Delivery, deliver
from bot.ending_lines import ending_text, kept_language
from bot.plan_messages import WEB_COMMAND
from bot.tell_terms import SECONDS_BETWEEN_SENDS

CHECK_EVERY_SECONDS: Final = 600
log: Final = logging.getLogger(__name__)


async def send_ending_reminders(
    bot: Bot, client: AvaClient, sleep: Callable[[float], Awaitable[None]] = asyncio.sleep
) -> int:
    """A message for each reminder owed, until Telegram says to wait; how many reached it."""
    reminders = PlanReminders(client)
    delivered = 0
    for number, due in enumerate(await reminders.due_on_telegram()):
        if number:
            await sleep(SECONDS_BETWEEN_SENDS)
        reminder = due["reminder"]
        language = kept_language(due["language"])
        text = ending_text(reminder, language, WEB_COMMAND)
        outcome = await deliver(bot.send_message(due["telegram_user_id"], text), "a plan reminder")
        if outcome in ENDS_ROUND:
            break
        if outcome == Delivery.LATER:
            continue
        if outcome == Delivery.SENT:
            delivered += 1
        is_delivered = outcome == Delivery.SENT
        await reminders.told(due["user_id"], reminder, is_delivered=is_delivered)
    return delivered


async def run_ending_reminders(
    bot: Bot, client: AvaClient, sleep: Callable[[float], Awaitable[None]] = asyncio.sleep
) -> None:
    """Forever; a failed round is logged and the next one tries again."""
    while True:
        try:
            await send_ending_reminders(bot, client, sleep)
        except Exception:
            log.exception("sending the plan reminders failed; trying again later")
        await sleep(CHECK_EVERY_SECONDS)
