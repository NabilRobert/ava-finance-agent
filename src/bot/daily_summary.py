"""The daily summary on Telegram (D42): the day's numbers in a fixed template, no model.

`run_daily_summaries` runs beside the bot's polling: every minute it asks Ava which
summaries are due, sends each in the person's language (kept from their last message),
and tells Ava it went. Each is sent on its own (`bot.delivery`): someone Telegram can't reach for
good is marked as sent too, so the bot doesn't try them every minute, and a busy Telegram
leaves that summary for the next minute without holding up the rest. `/summary on` and
`/summary off` switch it; the time is set on the web's Account page.

    **Yesterday · Sat 6 Dec**
    Spent                                         Rp185.000
    Income                                      Rp2.500.000
    Entries                                               6

    Top spending
    Makan                                          Rp95.000
"""

import asyncio
import logging
from collections.abc import Awaitable, Callable

from aiogram import Bot
from aiogram.filters import CommandObject
from aiogram.types import Message
from aiogram.utils.formatting import Bold, Pre, Text

from ava_client import AvaClient
from ava_client.people import DaySummaryJson
from bot import replies
from bot.cell import box, sendable
from bot.commands import SUMMARY_OFF, SUMMARY_ON
from bot.delivery import ENDS_ROUND, Delivery, deliver
from bot.figures import laid_out
from bot.layout import CARD_SEPARATOR, day_label
from bot.lines import Lines
from bot.people import BotContext

CHECK_EVERY_SECONDS = 60
log = logging.getLogger(__name__)


def summary_message(summary: DaySummaryJson, lines: Lines) -> Text:
    heading = lines.summary_today if summary["is_today"] else lines.summary_yesterday
    title = Bold(heading + CARD_SEPARATOR + day_label(summary["day"], lines))
    if not summary["entry_count"]:
        return Text(title, "\n", lines.summary_nothing, "\n\n", lines.summary_footer)
    return Text(title, "\n", Pre(box(_blocks(summary, lines))), "\n", lines.summary_footer)


def _blocks(summary: DaySummaryJson, lines: Lines) -> list[list[str]]:
    """The totals, one line per direction and currency (never mixed, D39), then the top
    spending categories under their own heading."""
    totals: list[list[str]] = []
    for each in summary["totals"]:
        if each["spent_minor"]:
            totals.append([lines.spent, replies.money(each["spent_minor"], each["currency"])])
        if each["income_minor"]:
            totals.append([lines.income, replies.money(each["income_minor"], each["currency"])])
    totals.append([lines.summary_entries, str(summary["entry_count"])])
    top = [
        [each["category"], replies.money(each["amount_minor"], each["currency"])]
        for each in summary["top_spending"]
    ]
    blocks = [laid_out(totals, None)]
    if top:
        blocks.append(laid_out(top, [lines.summary_top, ""]))
    return blocks


async def send_due_summaries(bot: Bot, client: AvaClient) -> int:
    """Sends every due summary; how many reached Telegram.

    Ava hands them over a page at a time (ava/entries/daily_summary.py: DUE_PER_REQUEST), so this
    asks again until a page brings nothing it hasn't already tried this round. A summary
    Telegram put off (LATER) comes back first on the next page; remembering what was tried
    stops the round there instead of sending it twice or asking for ever."""
    delivered, tried = 0, set[tuple[str, str]]()
    while True:
        page = [each for each in await client.due_summaries() if _key(each) not in tried]
        if not page:
            return delivered
        for summary in page:
            tried.add(_key(summary))
            outcome = await _send_one(bot, client, summary)
            if outcome in ENDS_ROUND:
                return delivered  # Telegram said to slow down, or refused the bot
            delivered += 1 if outcome == Delivery.SENT else 0


def _key(summary: DaySummaryJson) -> tuple[str, str]:
    return summary["user_id"], summary["day"]


async def _send_one(bot: Bot, client: AvaClient, summary: DaySummaryJson) -> Delivery:
    """How it went. Marked sent only when it reached Telegram or never can."""
    lines = replies.lines_in(summary["language"])
    content = sendable(summary_message(summary, lines))
    chat_id = summary["telegram_user_id"]
    # Ava lists only people with Telegram as due (ava/entries/daily_summary.py: due_summaries).
    assert chat_id is not None
    sending = bot.send_message(chat_id, **content)
    outcome = await deliver(sending, "a daily summary")
    if outcome in (Delivery.SENT, Delivery.GONE):
        await client.summary_sent(summary["user_id"], summary["day"])
    return outcome


async def run_daily_summaries(
    bot: Bot, client: AvaClient, sleep: Callable[[float], Awaitable[None]] = asyncio.sleep
) -> None:
    """Forever, once a minute; a failed round is logged and the next one tries again."""
    while True:
        try:
            await send_due_summaries(bot, client)
        except Exception:
            log.exception("sending the daily summaries failed; trying again in a minute")
        await sleep(CHECK_EVERY_SECONDS)


async def on_summary(
    message: Message, context: BotContext, command: CommandObject, user_id: str
) -> None:
    """`/summary on` or `/summary off`; anything else explains the two (approved only)."""
    lines = replies.lines_for(message.from_user)
    choice = (command.args or "").strip().lower()
    if choice not in (SUMMARY_ON, SUMMARY_OFF):
        await message.answer(lines.summary_usage)
        return
    settings = await context.client.set_daily_summary(user_id, is_enabled=choice == SUMMARY_ON)
    reply = (
        lines.summary_on.format(time=settings["at"]) if choice == SUMMARY_ON else lines.summary_off
    )
    await message.answer(reply)
