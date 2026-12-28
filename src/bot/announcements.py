"""Telegram's announcement messages (D142), sent by `run_announcements` beside polling.

Every minute it asks Yosan for the waiting ones (src/ava/bell/deliveries.py) and sends them
one a second, far under Telegram's limits, telling Yosan after each so a restart halfway
sends nobody twice. One person's failure never holds up the rest:
- Telegram can't reach the person for good (they blocked the bot): marked gone, never tried
  again;
- Telegram is busy for now: left waiting for the next round.
Someone frozen, blocked or deleting since it was published, or an announcement taken down,
is no longer in what Yosan gives.
"""

import asyncio
import logging
from collections.abc import Awaitable, Callable
from typing import Final

from aiogram import Bot

from ava_client import AvaClient
from ava_client.announcements import Announcements
from bot.announcement_lines import announcement_message
from bot.delivery import Delivery, deliver
from bot.tell_terms import SECONDS_BETWEEN_SENDS

CHECK_EVERY_SECONDS: Final = 60
log: Final = logging.getLogger(__name__)
type Sleep = Callable[[float], Awaitable[None]]


async def send_announcements(bot: Bot, client: AvaClient, sleep: Sleep = asyncio.sleep) -> int:
    """One page of waiting messages; how many reached Telegram."""
    announcements = Announcements(client)
    delivered = 0
    for index, due in enumerate(await announcements.due_on_telegram()):
        if index > 0:
            await sleep(SECONDS_BETWEEN_SENDS)
        content = announcement_message(due["title"], due["body"])
        sending = bot.send_message(due["telegram_user_id"], **content.as_kwargs())
        outcome = await deliver(sending, "an announcement")
        if outcome == Delivery.LATER:
            continue
        delivered += 1 if outcome == Delivery.SENT else 0
        told = "sent" if outcome == Delivery.SENT else "gone"
        await announcements.told(due["announcement_id"], due["user_id"], told)
    return delivered


async def run_announcements(bot: Bot, client: AvaClient, sleep: Sleep = asyncio.sleep) -> None:
    """Forever; a failed round is logged and the next one tries again."""
    while True:
        try:
            await send_announcements(bot, client, sleep)
        except Exception:
            log.exception("sending the announcements failed; trying again later")
        await sleep(CHECK_EVERY_SECONDS)
