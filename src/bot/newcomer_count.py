"""The admin's daily count of new accounts (D78): "New today: N", once a day.

Sign-up is open, so the admin hears of each newcomer as it happens (bot/decisions.py) and
gets this count each evening to see the trend at a glance. A day with no newcomers sends
nothing, so the admin's chat stays quiet. It needs the admin's Telegram id and AVA_ADMIN_KEY;
without either the loop doesn't start.
"""

import asyncio
import logging
from collections.abc import Awaitable, Callable
from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

from aiogram import Bot

from ava_client import AvaClient
from bot.replies import newcomers_today

log = logging.getLogger(__name__)

# The admin reads Jakarta time, like Ava's default for its people (ava/people/approvals.py).
COUNT_TIME_ZONE = ZoneInfo("Asia/Jakarta")
COUNT_AT = time(21, 0)  # the evening, after most of the day's sign-ups
HOURS_COUNTED = 24


def seconds_until_next_count(now: datetime) -> float:
    """From `now` (any time zone) to the next COUNT_AT in Jakarta."""
    local = now.astimezone(COUNT_TIME_ZONE)
    target = datetime.combine(local.date(), COUNT_AT, COUNT_TIME_ZONE)
    if target <= local:
        target += timedelta(days=1)
    return (target - local).total_seconds()


async def send_newcomer_count(
    bot: Bot, client: AvaClient, admin_telegram_id: int, admin_key: str
) -> int:
    """Sends the last day's count to the admin; returns it (0 sends nothing)."""
    answer = await client.call(
        "GET",
        "/v1/admin/newcomers",
        params={"hours": HOURS_COUNTED},
        extra_headers={"X-Admin-Key": admin_key},
    )
    answer.raise_for_status()
    count = int(answer.json()["count"])
    if count > 0:
        await bot.send_message(admin_telegram_id, newcomers_today(count), parse_mode=None)
    return count


async def run_newcomer_count(
    bot: Bot,
    client: AvaClient,
    admin: tuple[int, str],
    sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
) -> None:
    """Forever, once a day; a failed day is logged and the next one tries again."""
    admin_telegram_id, admin_key = admin
    while True:
        await sleep(seconds_until_next_count(datetime.now(COUNT_TIME_ZONE)))
        try:
            await send_newcomer_count(bot, client, admin_telegram_id, admin_key)
        except Exception:
            log.exception("sending the admin's newcomer count failed; trying again tomorrow")
