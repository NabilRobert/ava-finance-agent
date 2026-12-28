"""Telegram's question "choose your Yosan username" (D144), sent by `run_username_notices`
beside polling, with a button that uses the suggestion.

Every 10 minutes it asks Yosan who on Telegram is owed it (ava/people/username_notices.py:
let in, done with the setup, accepted v11, no username, not asked in the last 7 days), sends
each in their kept language and tells Yosan they were asked. As the plan reminders do:
- Telegram can't reach the person for good: marked asked too, so they aren't tried every
  round;
- a network or server failure: that one person stays owed, and the round goes on;
- Telegram says to slow down or refuses the bot (ENDS_ROUND): the round stops there, and
  the rest stay owed;
- SECONDS_BETWEEN_SENDS between messages, since the first round after v11 asks everyone.
"""

import asyncio
import logging
from collections.abc import Awaitable, Callable
from typing import Final

from aiogram import Bot

from ava_client import AvaClient
from ava_client.username_notices import UsernameNotices
from bot.delivery import ENDS_ROUND, Delivery, deliver
from bot.ending_lines import kept_language
from bot.tell_terms import SECONDS_BETWEEN_SENDS
from bot.username_chat import question_text
from bot.usernames import use_button

CHECK_EVERY_SECONDS: Final = 600
log: Final = logging.getLogger(__name__)


async def send_username_notices(
    bot: Bot, client: AvaClient, sleep: Callable[[float], Awaitable[None]] = asyncio.sleep
) -> int:
    """The question for each person owed it, until a round-ending answer; how many reached it."""
    notices = UsernameNotices(client)
    delivered = 0
    for number, owed in enumerate(await notices.due_on_telegram()):
        if number:
            await sleep(SECONDS_BETWEEN_SENDS)
        language = kept_language(owed["language"])
        sending = bot.send_message(
            owed["telegram_user_id"],
            question_text(owed["suggestion"], owed["is_reminder"], language),
            parse_mode=None,
            reply_markup=use_button(owed["suggestion"], language),
        )
        outcome = await deliver(sending, "a username question")
        if outcome in ENDS_ROUND:
            break
        if outcome == Delivery.LATER:
            continue
        if outcome == Delivery.SENT:
            delivered += 1
        await notices.asked(owed["user_id"])
    return delivered


async def run_username_notices(
    bot: Bot, client: AvaClient, sleep: Callable[[float], Awaitable[None]] = asyncio.sleep
) -> None:
    """Forever; a failed round is logged and the next one tries again."""
    while True:
        try:
            await send_username_notices(bot, client, sleep)
        except Exception:
            log.exception("asking for usernames failed; trying again later")
        await sleep(CHECK_EVERY_SECONDS)
