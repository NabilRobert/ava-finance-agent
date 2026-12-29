"""The tips under a saved entry (D152) as Telegram words them, and their texts in each
language."""

from collections.abc import AsyncGenerator
from pathlib import Path

import httpx
import pytest

from ava.entries.chat_tip_kinds import ChatTip
from ava.parsing.message import ParsedEntry, read_message
from ava_client import AvaClient
from bot.language import LANGUAGES, Language
from bot.lines_en import EN
from bot.lines_id import ID
from bot.people import BotContext
from bot.save_tips import offered_tips, telegram_tip_line
from bot.tip_lines import ANOTHER_DAY_EXAMPLES, TIP_LINES, can_show

from ..conftest import Databases
from ..support.bot_conversation import Conversation, talk_to_bot
from ..support.fake_telegram import last_buttons


@pytest.fixture
async def talk(databases: Databases, tmp_path: Path) -> AsyncGenerator[Conversation]:
    async with talk_to_bot(databases, tmp_path) as conversation:
        yield conversation


def test_every_tip_has_a_line_in_every_language() -> None:
    for language, lines in TIP_LINES.items():
        assert set(lines) == set(ChatTip), language


@pytest.mark.parametrize("language", list(ANOTHER_DAY_EXAMPLES))
def test_the_other_day_example_is_read_as_yesterday(language: Language) -> None:
    read = read_message(ANOTHER_DAY_EXAMPLES[language])
    assert isinstance(read, ParsedEntry) and read.said_date is not None
    assert read.said_date.days_back == 1


def test_telegram_names_its_own_command_and_button() -> None:
    assert telegram_tip_line("web", "id", ID) == (
        "Tahukah kamu? Kirim “/web” untuk membuka dasbormu."
    )
    assert telegram_tip_line("change_category", "en", EN) == (
        f"Did you know? Wrong category? Change it with “{EN.category_button}” before saving,"
        " and Yosan remembers it."
    )


def test_no_tip_or_an_unknown_one_adds_no_line() -> None:
    assert telegram_tip_line(None, "en", EN) is None
    assert telegram_tip_line("a_tip_from_a_newer_ava", "en", EN) is None


def test_the_other_day_tip_waits_in_a_language_that_cant_say_it() -> None:
    assert [can_show(ChatTip.ANOTHER_DAY, language) for language in LANGUAGES] == [
        language in ANOTHER_DAY_EXAMPLES for language in LANGUAGES
    ]


async def test_assets_and_reports_are_offered_only_when_they_are_on() -> None:
    async with httpx.AsyncClient() as http:  # never called: only the switches are read
        client = AvaClient(http, "caller-key", "telegram")
        closed = BotContext(client, None)
        opened = BotContext(client, None, assets_open=True, reports_on=True)
    assert {"assets", "sheet", "report"} & set(offered_tips(closed, "en")) == set()
    assert {"assets", "sheet", "report"} <= set(offered_tips(opened, "en"))


async def test_the_third_save_shows_the_web_tip_under_its_card(talk: Conversation) -> None:
    await talk.person.say("/start")
    await talk.person.tap(last_buttons(talk.session)[0])
    await talk.set_up()
    for amount in ("10rb", "20rb", "30rb"):
        await talk.person.say(f"kopi {amount}")
        save = next(data for data in last_buttons(talk.session) if data.startswith("save:"))
        await talk.person.tap(save)
    # The tip is part of the saved card's own message, edited in place.
    assert talk.seen()[-1].endswith("\n\nDid you know? Send “/web” to open your dashboard.")
