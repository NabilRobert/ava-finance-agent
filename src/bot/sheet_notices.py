"""One Telegram message when a sheet is lost (A6a, design section 3): Google said not found or
no edit access, so Yosan stopped writing. Someone who only uses Telegram never sees the web
card, so the bot tells them, once per loss.

`run_lost_sheet_notices` runs beside the bot's polling, like the daily summary: every minute
it asks Yosan for the losses not told yet, sends each in the person's kept language with
🔁 Coba lagi, and tells Yosan it went (src/ava/sheet/notices.py). Each loss is sent on its
own, so one person's failure never holds up the rest:
- Telegram can't reach the person for good (they blocked the bot, the chat is gone): the
  loss is marked told too, so the bot doesn't try them again every minute;
- Telegram is busy or unreachable for now: the loss is left untold, for the next minute.
"""

import asyncio
import logging
from collections.abc import Awaitable, Callable

from aiogram import Bot

from ava_client import AvaClient
from ava_client.sheet import Sheet
from bot.delivery import ENDS_ROUND, Delivery, deliver
from bot.sheet_cards import lost_buttons, lost_text
from bot.sheet_lines import sheet_lines_in

CHECK_EVERY_SECONDS = 60
log = logging.getLogger(__name__)


async def send_lost_notices(bot: Bot, client: AvaClient) -> int:
    """A message for each loss not told yet; how many reached Telegram."""
    sheet = Sheet(client)
    delivered = 0
    for loss in await sheet.lost():
        lines = sheet_lines_in(loss["language"])
        text = lost_text(loss["lost_reason"], lines)
        sending = bot.send_message(loss["telegram_user_id"], text, reply_markup=lost_buttons(lines))
        outcome = await deliver(sending, "a lost-sheet message")
        if outcome in ENDS_ROUND:
            break  # Telegram said to slow down, or refused the bot: nobody is marked
        if outcome == Delivery.LATER:
            continue
        if outcome == Delivery.SENT:
            delivered += 1
        await sheet.told(loss["user_id"], loss["lost_at"])
    return delivered


async def run_lost_sheet_notices(
    bot: Bot, client: AvaClient, sleep: Callable[[float], Awaitable[None]] = asyncio.sleep
) -> None:
    """Forever; a failed round is logged and the next one tries again."""
    while True:
        try:
            await send_lost_notices(bot, client)
        except Exception:
            log.exception("sending the lost-sheet messages failed; trying again later")
        await sleep(CHECK_EVERY_SECONDS)
