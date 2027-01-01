"""The daily summary on the bot's side (D42): the fixed template, sending what is due, the
once-a-minute loop and /summary. Ava's side is in test_daily_summary.py."""

import asyncio
from datetime import date
from pathlib import Path
from typing import TypedDict, Unpack, cast

import pytest
from aiogram import Bot
from aiogram.exceptions import TelegramForbiddenError
from aiogram.methods import SendMessage
from sqlalchemy import select

from ava.content.tables import users
from ava_client import AvaClient
from ava_client.people import CurrencyTotalJson, DaySummaryJson, TopSpendingJson
from bot import daily_summary
from bot.cell import SendArguments, box_problems
from bot.daily_summary import run_daily_summaries, send_due_summaries, summary_message
from bot.language import Language
from bot.lines_en import EN
from bot.replies import LINES

from ..conftest import Databases
from ..support.bot_clock import pin_bot_today
from ..support.bot_conversation import Conversation, talk_to_bot
from ..support.fake_telegram import last_buttons

BLOCKED_CHAT = 13
THE_NEXT_DAY = date(2026, 12, 8)  # a day after the usual summary's, in the same year


class SummaryChanges(TypedDict, total=False):
    """What a test changes on the usual summary: any of its fields."""

    user_id: str
    telegram_user_id: int | None
    language: str | None
    day: str
    is_today: bool
    entry_count: int
    totals: list[CurrencyTotalJson]
    top_spending: list[TopSpendingJson]


def _summary(**changes: Unpack[SummaryChanges]) -> DaySummaryJson:
    summary: DaySummaryJson = {
        "user_id": "u1",
        "telegram_user_id": 42,
        "language": "en",
        "day": "2026-12-07",
        "is_today": False,
        "entry_count": 6,
        "totals": [{"currency": "IDR", "spent_minor": 185_000, "income_minor": 2_500_000}],
        "top_spending": [
            {"category": "Makan", "currency": "IDR", "amount_minor": 95_000},
            {"category": "Transport", "currency": "IDR", "amount_minor": 50_000},
        ],
    }
    summary.update(changes)
    return summary


class FakeClient:
    def __init__(self, due: list[DaySummaryJson], failures: int = 0) -> None:
        self.due, self.failures, self.sent = due, failures, list[tuple[str, str]]()

    async def due_summaries(self) -> list[DaySummaryJson]:
        if self.failures:
            self.failures -= 1
            raise ConnectionError("Ava is restarting")
        due, self.due = self.due, []
        return due

    async def summary_sent(self, user_id: str, day: str) -> None:
        self.sent.append((user_id, day))


class FakeBot:
    def __init__(self) -> None:
        self.messages: list[tuple[int, str]] = []

    async def send_message(self, chat_id: int, **content: Unpack[SendArguments]) -> None:
        if chat_id == BLOCKED_CHAT:
            method = SendMessage(chat_id=chat_id, text="")
            raise TelegramForbiddenError(method=method, message="bot was blocked by the user")
        self.messages.append((chat_id, content["text"]))


@pytest.mark.parametrize("language", ["en", "id", "ja"])
def test_the_summary_fits_the_box_in_every_language(language: Language) -> None:
    message = summary_message(_summary(), LINES[language])
    assert box_problems(message) == []


def test_the_summary_shows_the_totals_the_count_and_the_top_categories(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    pin_bot_today(monkeypatch, THE_NEXT_DAY)
    text = summary_message(_summary(), EN).as_kwargs()["text"]
    assert text.startswith("Yesterday · Mon 7 Dec\n")
    for piece in ("Spent", "Rp185.000", "Income", "Rp2.500.000", "Entries", "Top spending"):
        assert piece in text
    assert text.index("Makan") < text.index("Transport")
    assert text.endswith(EN.summary_footer)


def test_a_day_with_nothing_noted_gets_a_short_nudge(monkeypatch: pytest.MonkeyPatch) -> None:
    pin_bot_today(monkeypatch, THE_NEXT_DAY)
    message = summary_message(_summary(entry_count=0, totals=[], top_spending=[]), EN)
    assert message.as_kwargs()["text"] == (
        f"Yesterday · Mon 7 Dec\n{EN.summary_nothing}\n\n{EN.summary_footer}"
    )


async def test_due_summaries_go_in_each_persons_language_and_are_marked_sent() -> None:
    client = FakeClient([_summary(language="ja"), _summary(user_id="u2", telegram_user_id=7)])
    bot = FakeBot()
    delivered = await send_due_summaries(cast(Bot, bot), cast(AvaClient, client))
    assert delivered == 2
    assert [chat for chat, _ in bot.messages] == [42, 7]
    assert bot.messages[0][1].startswith(LINES["ja"].summary_yesterday)
    assert client.sent == [("u1", "2026-12-07"), ("u2", "2026-12-07")]


class PagedClient:
    """Ava's due list two at a time, each page without what was already marked sent."""

    def __init__(self, due: list[DaySummaryJson]) -> None:
        self.due, self.pages = due, 0

    async def due_summaries(self) -> list[DaySummaryJson]:
        self.pages += 1
        return self.due[:2]

    async def summary_sent(self, user_id: str, day: str) -> None:
        self.due = [each for each in self.due if (each["user_id"], each["day"]) != (user_id, day)]


async def test_the_bot_asks_for_the_next_page_until_every_due_summary_is_sent() -> None:
    due = [_summary(user_id=f"u{number}", telegram_user_id=number) for number in range(1, 6)]
    client, bot = PagedClient(due), FakeBot()
    delivered = await send_due_summaries(cast(Bot, bot), cast(AvaClient, client))
    assert delivered == 5
    assert [chat for chat, _ in bot.messages] == [1, 2, 3, 4, 5]
    assert client.pages == 4  # three pages of summaries, then an empty one


async def test_someone_who_blocked_the_bot_is_marked_so_they_are_not_retried() -> None:
    client = FakeClient([_summary(telegram_user_id=BLOCKED_CHAT)])
    delivered = await send_due_summaries(cast(Bot, FakeBot()), cast(AvaClient, client))
    assert (delivered, client.sent) == (0, [("u1", "2026-12-07")])


async def test_a_failed_round_does_not_stop_the_loop() -> None:
    client, bot = FakeClient([_summary()], failures=1), FakeBot()
    rounds: list[float] = []

    async def counted_sleep(seconds: float) -> None:
        rounds.append(seconds)
        if len(rounds) == 2:
            raise asyncio.CancelledError

    with pytest.raises(asyncio.CancelledError):
        await run_daily_summaries(cast(Bot, bot), cast(AvaClient, client), sleep=counted_sleep)
    assert rounds == [daily_summary.CHECK_EVERY_SECONDS] * 2
    assert len(bot.messages) == 1  # the second round sent it


async def _approved(talk: Conversation) -> Conversation:
    await talk.person.say("/start")
    await talk.person.tap(last_buttons(talk.session)[0])
    await talk.set_up()
    return talk


async def test_summary_off_stops_it_and_on_brings_it_back(
    databases: Databases, tmp_path: Path
) -> None:
    async with talk_to_bot(databases, tmp_path) as talk:
        await _approved(talk)
        await talk.person.say("/summary off")
        async with databases.owner.connect() as connection:
            is_on = await connection.scalar(
                select(users.c.summary_enabled).where(users.c.user_id == await talk.user_id())
            )
        await talk.person.say("/summary on")
        await talk.person.say("/summary")
    assert is_on is False
    assert talk.seen()[-3:] == [
        EN.summary_off,
        EN.summary_on.format(time="00:01"),
        EN.summary_usage,
    ]
