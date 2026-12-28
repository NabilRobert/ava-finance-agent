"""Telegram's announcement messages (D142), sent by `run_announcements` beside polling.

Every minute it asks Yosan for the waiting ones (src/ava/bell/deliveries.py) and sends them
one a second, far under Telegram's limits. Each person is claimed before their message goes
(bell/telegram_claims.py), so Yosan failing after a send can't make the next round send it
again: at most one message each, and they always have it in the bell. Telegram's answer:
- sent: the claim stands;
- gone for good (they blocked the bot): marked gone, never tried again;
- refused, busy or slow down: it surely didn't go, so it is given back and the round ends
  there, as the plan reminders' does; the rest wait for the next round;
- unknown (the network or Telegram's server failed mid-send): it may have gone, so the claim
  stands and the round ends.
Someone frozen, blocked or deleting since it was published, or an announcement taken down,
can't be claimed.
"""

import asyncio
import logging
from collections.abc import Awaitable, Callable
from enum import Enum
from typing import Final

from aiogram import Bot
from aiogram.exceptions import (
    TelegramAPIError,
    TelegramNetworkError,
    TelegramRetryAfter,
    TelegramServerError,
)

from ava_client import AvaClient
from ava_client.announcements import Announcements, TelegramAnnouncementJson
from bot.announcement_lines import announcement_message
from bot.tell_terms import SECONDS_BETWEEN_SENDS

CHECK_EVERY_SECONDS: Final = 60
log: Final = logging.getLogger(__name__)
type Sleep = Callable[[float], Awaitable[None]]


class Sent(Enum):
    """How one send went. bot/delivery.py's `deliver` puts REFUSED and UNKNOWN together as
    "later", which is right for a loop that may send twice but not for a claimed message."""

    YES = "yes"
    GONE = "gone"  # Telegram can't reach them for good
    REFUSED = "refused"  # busy or slow down: surely not sent
    UNKNOWN = "unknown"  # the network or Telegram failed mid-send: it may have gone


async def send_announcements(bot: Bot, client: AvaClient, sleep: Sleep = asyncio.sleep) -> int:
    """One page of waiting messages, until Telegram says to wait; how many reached it."""
    announcements = Announcements(client)
    delivered = 0
    for index, due in enumerate(await announcements.due_on_telegram()):
        if index > 0:
            await sleep(SECONDS_BETWEEN_SENDS)
        if not await announcements.claim(due["announcement_id"], due["user_id"]):
            continue
        sent = await _send(bot, due)
        if sent == Sent.YES:
            delivered += 1
            continue
        if sent == Sent.GONE:
            await announcements.gone(due["announcement_id"], due["user_id"])
            continue
        if sent == Sent.REFUSED:
            await announcements.give_back(due["announcement_id"], due["user_id"])
        break  # Telegram is in trouble: the rest wait for the next round
    return delivered


async def _send(bot: Bot, due: TelegramAnnouncementJson) -> Sent:
    """Only the error's type is logged: its text can carry the chat id."""
    content = announcement_message(due["title"], due["body"])
    try:
        await bot.send_message(due["telegram_user_id"], **content.as_kwargs())
    except TelegramRetryAfter:
        log.info("an announcement waits: Telegram says to slow down")
        return Sent.REFUSED
    except (TelegramNetworkError, TelegramServerError) as error:
        log.info("an announcement may not have gone: %s", type(error).__name__)
        return Sent.UNKNOWN
    except TelegramAPIError as error:
        log.info("an announcement can't be sent: %s", type(error).__name__)
        return Sent.GONE
    return Sent.YES


async def run_announcements(bot: Bot, client: AvaClient, sleep: Sleep = asyncio.sleep) -> None:
    """Forever; a failed round is logged and the next one tries again."""
    while True:
        try:
            await send_announcements(bot, client, sleep)
        except Exception:
            log.exception("sending the announcements failed; trying again later")
        await sleep(CHECK_EVERY_SECONDS)
