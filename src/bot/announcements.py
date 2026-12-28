"""Telegram's announcement messages (D142), sent by `run_announcements` beside polling.

Every minute it asks Yosan for the waiting ones (src/ava/bell/deliveries.py) and sends them
one a second, far under Telegram's limits. Each person is claimed before their message goes
(bell/telegram_claims.py), so Yosan failing after a send can't make the next round send it
again: at most one message each, and they always have it in the bell. Telegram's answer,
as bot/delivery.py's `deliver` sorts it:
- SENT: the claim stands;
- GONE (they blocked the bot, the chat is gone): marked gone, never tried again;
- SLOW_DOWN or BOT_REFUSED: it surely didn't go, so it is given back and the round ends
  there, as every loop's does; the rest wait for the next round;
- LATER (the network or Telegram's server failed mid-send): it may have gone, so the claim
  stands. The round ends too: the loops that may send twice go on to the next person, but
  here each one claimed in an outage would be counted sent without being sent.
Someone frozen, blocked or deleting since it was published, or an announcement taken down,
can't be claimed.
"""

import asyncio
import logging
from collections.abc import Awaitable, Callable
from typing import Final

from aiogram import Bot

from ava_client import AvaClient
from ava_client.announcements import Announcements, TelegramAnnouncementJson
from bot.announcement_lines import announcement_message
from bot.delivery import ENDS_ROUND, Delivery, deliver
from bot.tell_terms import SECONDS_BETWEEN_SENDS

CHECK_EVERY_SECONDS: Final = 60
log: Final = logging.getLogger(__name__)
type Sleep = Callable[[float], Awaitable[None]]


async def send_announcements(bot: Bot, client: AvaClient, sleep: Sleep = asyncio.sleep) -> int:
    """One page of waiting messages, until Telegram says to wait; how many reached it."""
    announcements = Announcements(client)
    delivered = 0
    for index, due in enumerate(await announcements.due_on_telegram()):
        if index > 0:
            await sleep(SECONDS_BETWEEN_SENDS)
        if not await announcements.claim(due["announcement_id"], due["user_id"]):
            continue
        outcome = await _send(bot, due)
        if outcome == Delivery.SENT:
            delivered += 1
            continue
        if outcome == Delivery.GONE:
            await announcements.gone(due["announcement_id"], due["user_id"])
            continue
        if outcome in ENDS_ROUND:
            await announcements.give_back(due["announcement_id"], due["user_id"])
        break  # Telegram is in trouble: the rest wait for the next round
    return delivered


async def _send(bot: Bot, due: TelegramAnnouncementJson) -> Delivery:
    content = announcement_message(due["title"], due["body"])
    sending = bot.send_message(due["telegram_user_id"], **content.as_kwargs())
    return await deliver(sending, "an announcement")


async def run_announcements(bot: Bot, client: AvaClient, sleep: Sleep = asyncio.sleep) -> None:
    """Forever; a failed round is logged and the next one tries again."""
    while True:
        try:
            await send_announcements(bot, client, sleep)
        except Exception:
            log.exception("sending the announcements failed; trying again later")
        await sleep(CHECK_EVERY_SECONDS)
