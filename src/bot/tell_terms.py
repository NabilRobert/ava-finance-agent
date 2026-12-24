"""`ava-bot tell-terms`: telling people once in chat that the terms changed (D106).

Agreement v8 needs no fresh acceptance, so nobody is stopped to read it; instead each person
hears once, in their language, what changed and where to read it. Run by hand on the server
after a deploy (app.py wires the command). A run:
1. asks Yosan to keep the notice for every WhatsApp-only person's next reply, since Yosan
   never writes first on WhatsApp (D89);
2. pages through the Telegram people owed it, sends each their text from Yosan, and marks
   them told, so a second run tells nobody twice.

Sends go out one a second. Telegram allows about 30 a second, but nothing here is urgent,
and a slow run never trips its flood limit or crowds out the running bot's replies.
Each send goes through `bot.delivery`, as the daily summary's do: GONE (Telegram refused for
good) is marked told too, and LATER is left for the next run.
"""

import asyncio
from collections.abc import Awaitable, Callable
from dataclasses import dataclass

from aiogram import Bot
from aiogram.types import LinkPreviewOptions

from ava_client import AvaClient
from ava_client.terms_notice import (
    DueTermsNoticeJson,
    LanguageCountsJson,
    TermsNoticeCountsJson,
    due_terms_notices,
    queue_whatsapp_terms,
    terms_notice_counts,
    terms_told,
)
from bot.delivery import Delivery, deliver

SECONDS_BETWEEN_SENDS = 1.0  # deliberately far under Telegram's ~30 a second


@dataclass
class TellReport:
    """What one run did."""

    whatsapp_queued: int  # newly kept for a WhatsApp-only person's next reply
    sent: int = 0  # reached Telegram, marked told
    unreachable: int = 0  # Telegram refused for good (blocked, chat gone), marked told
    later: int = 0  # Telegram busy for now; not marked, so the next run tries again

    def count(self, outcome: Delivery) -> None:
        if outcome == Delivery.SENT:
            self.sent += 1
        elif outcome == Delivery.GONE:
            self.unreachable += 1
        else:
            self.later += 1


async def tell_terms(
    bot: Bot, client: AvaClient, sleep: Callable[[float], Awaitable[None]] = asyncio.sleep
) -> TellReport:
    """Queues WhatsApp, then tells every Telegram person owed the notice; what happened.

    Yosan's due list comes a page at a time, in the same order, and keeps a person in it
    until marked told. A LATER person is not marked, so they come back on every page:
    remembering who was tried ends the run once a page brings nobody new, instead of
    sending to them again or asking for ever. A re-run picks them up."""
    report = TellReport(whatsapp_queued=await queue_whatsapp_terms(client))
    tried: set[str] = set()
    while True:
        page = [each for each in await due_terms_notices(client) if each["user_id"] not in tried]
        if not page:
            return report
        for person in page:
            if tried:  # a pause between sends, none before the first
                await sleep(SECONDS_BETWEEN_SENDS)
            tried.add(person["user_id"])
            report.count(await _tell_one(bot, client, person))


async def _tell_one(bot: Bot, client: AvaClient, person: DueTermsNoticeJson) -> Delivery:
    """Sends Yosan's text as it is; marked told unless Telegram said to try later."""
    sending = bot.send_message(
        person["telegram_user_id"],
        person["text"],
        # The /terms link would otherwise unfold into a preview card under the notice.
        link_preview_options=LinkPreviewOptions(is_disabled=True),
    )
    outcome = await deliver(sending, "a terms notice")
    if outcome != Delivery.LATER:
        await terms_told(client, person["user_id"])
    return outcome


async def owed_counts(client: AvaClient) -> list[str]:
    """Who is owed the notice, as lines to print: the dry run's whole output."""
    return counts_lines(await terms_notice_counts(client))


def counts_lines(counts: TermsNoticeCountsJson) -> list[str]:
    return [
        f"agreement v{counts['version']}, owed the notice:",
        f"telegram: {_by_language(counts['telegram'])}",
        f"whatsapp (with their next reply): {_by_language(counts['whatsapp'])}",
    ]


def _by_language(counts: LanguageCountsJson) -> str:
    return f"id {counts['id']}, en {counts['en']}, ja {counts['ja']}"


def report_lines(report: TellReport) -> list[str]:
    return [
        f"whatsapp queued: {report.whatsapp_queued}",
        f"telegram sent: {report.sent}",
        f"telegram unreachable for good (marked told): {report.unreachable}",
        f"telegram busy, left for the next run: {report.later}",
    ]
