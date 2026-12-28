"""`ava-bot tell-terms`: telling people once in chat that the terms changed (D106).

For a version that needs no fresh acceptance (v8 to v10), nobody is stopped to read it; each
person hears once, in their language, what changed and where to read it. Run by hand on the server
after a deploy (app.py wires the command). A run:
1. asks Yosan to keep the notice for every WhatsApp-only person's next reply, since Yosan
   never writes first on WhatsApp (D89);
2. pages through the Telegram people owed it, sends each their text from Yosan, and marks
   them told, so a second run tells nobody twice;
3. counts who is still owed it, so the report says whether a re-run is worth starting.
One run at a time: a run takes Yosan's lock first and gives it back at the end, and a second
run is refused with "another run is in progress" (agreement/notice_runs.py).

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
    AnotherRunInProgress,
    DueTermsNoticeJson,
    LanguageCountsJson,
    TermsNoticeCountsJson,
    due_terms_notices,
    end_terms_run,
    queue_whatsapp_terms,
    renew_terms_run,
    start_terms_run,
    terms_notice_counts,
    terms_told,
)
from bot.delivery import ENDS_ROUND, Delivery, deliver

SECONDS_BETWEEN_SENDS = 1.0  # deliberately far under Telegram's ~30 a second
# Why a run stopped before the end; nobody after it was marked, so a re-run tells the rest.
STOPPED_LINES: dict[Delivery, str] = {
    Delivery.SLOW_DOWN: "stopped early: Telegram asked the bot to slow down; run it again later",
    Delivery.BOT_REFUSED: (
        "stopped early: Telegram refused the bot (check TELEGRAM_BOT_TOKEN, and that no other "
        "copy of the bot is running); nothing more was sent"
    ),
}


@dataclass
class TellReport:
    """What one run did."""

    whatsapp_queued: int  # newly kept for a WhatsApp-only person's next reply
    sent: int = 0  # reached Telegram, marked told
    unreachable: int = 0  # Telegram refused for good (blocked, chat gone), marked told
    later: int = 0  # Telegram busy for now; not marked, so the next run tries again
    still_owed: int = 0  # Telegram people owed it once the run ended: busy, or new since
    was_taken_over: bool = False  # stalled past its lease; another run sends the rest
    stopped_by: Delivery | None = None  # SLOW_DOWN or BOT_REFUSED ended the run; None: it didn't

    def count(self, outcome: Delivery) -> None:
        if outcome == Delivery.SENT:
            self.sent += 1
        elif outcome == Delivery.GONE:
            self.unreachable += 1
        elif outcome == Delivery.LATER:
            self.later += 1
        else:
            self.stopped_by = outcome


async def tell_terms(
    bot: Bot, client: AvaClient, sleep: Callable[[float], Awaitable[None]] = asyncio.sleep
) -> TellReport:
    """Queues WhatsApp, then tells every Telegram person owed the notice; what happened.

    Raises AnotherRunInProgress, sending nothing, while another run holds the lock."""
    run_id = await start_terms_run(client)
    try:
        report = TellReport(whatsapp_queued=await queue_whatsapp_terms(client))
        await _tell_telegram(bot, client, run_id, report, sleep)
    finally:
        await end_terms_run(client, run_id)
    telegram = (await terms_notice_counts(client))["telegram"]
    report.still_owed = telegram["id"] + telegram["en"] + telegram["ja"]
    return report


async def _tell_telegram(
    bot: Bot,
    client: AvaClient,
    run_id: str,
    report: TellReport,
    sleep: Callable[[float], Awaitable[None]],
) -> None:
    """Each page starts after the last person of the one before. A LATER person stays owed,
    so a page asked for from the top would bring them back first; enough of them filled
    every page and the run ended without trying anyone after them (bug 119). A re-run
    starts from the top, and tries them again.

    Before each send the run checks it still holds the lock. A run that stalled past its
    lease was taken over, and the run that took over starts from the top: sending the rest
    of the page it already fetched would reach the same people twice. It stops instead."""
    after: str | None = None
    is_first = True
    try:
        while page := await due_terms_notices(client, run_id, after):
            for person in page:
                if not is_first:  # a pause between sends, none before the first
                    await sleep(SECONDS_BETWEEN_SENDS)
                is_first = False
                await renew_terms_run(client, run_id)
                report.count(await _tell_one(bot, client, person))
                if report.stopped_by is not None:
                    return  # every send after this one would fail the same way
            after = page[-1]["user_id"]
    except AnotherRunInProgress:
        report.was_taken_over = True


async def _tell_one(bot: Bot, client: AvaClient, person: DueTermsNoticeJson) -> Delivery:
    """Sends Yosan's text as it is; marked told unless Telegram said to try later."""
    sending = bot.send_message(
        person["telegram_user_id"],
        person["text"],
        # The /terms link would otherwise unfold into a preview card under the notice.
        link_preview_options=LinkPreviewOptions(is_disabled=True),
    )
    outcome = await deliver(sending, "a terms notice")
    if outcome in (Delivery.SENT, Delivery.GONE):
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
        *(["stopped early: another run took over"] if report.was_taken_over else []),
        *([STOPPED_LINES[report.stopped_by]] if report.stopped_by in ENDS_ROUND else []),
        f"still owed: {report.still_owed}",
    ]
