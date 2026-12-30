"""What a newcomer on Telegram hears about the free month and the price before agreeing (D160)."""

import re
from collections.abc import AsyncGenerator
from pathlib import Path

import pytest

from bot import agreement
from bot.language import Language
from bot.offer_lines import OFFER_LINES, telegram_offer

from ..conftest import Databases
from ..support.bot_conversation import Conversation, talk_to_bot
from .test_bot_agreement import SUMMARY_EN, TELEGRAM_LONGEST_MESSAGE, TERMS_URL

WEB_URL = "http://127.0.0.1:8080"


@pytest.fixture
async def talk(databases: Databases, tmp_path: Path) -> AsyncGenerator[Conversation]:
    async with talk_to_bot(databases, tmp_path, is_paying=True) as conversation:
        yield conversation


async def test_a_newcomer_hears_the_free_month_and_where_the_price_is(talk: Conversation) -> None:
    await talk.person.say("/start")
    offer = telegram_offer("en", WEB_URL)
    assert talk.seen() == [f"{offer}\n\n{SUMMARY_EN}"]
    assert f"{WEB_URL}/about" in offer


async def test_while_plans_have_no_start_day_nothing_is_promised(
    databases: Databases, tmp_path: Path
) -> None:
    async with talk_to_bot(databases, tmp_path) as talk:
        await talk.person.say("/start")
        assert talk.seen() == [SUMMARY_EN]


@pytest.mark.parametrize("language", list(OFFER_LINES))
def test_telegram_names_no_price_and_the_whole_message_still_fits(language: Language) -> None:
    offer = telegram_offer(language, "https://a-long-enough-domain.example.com")
    assert not re.search(r"Rp|[0-9]{4}", offer)
    summary = agreement.summary_text(language, 11, TERMS_URL, is_renewal=False)
    assert len(f"{offer}\n\n{summary}") <= TELEGRAM_LONGEST_MESSAGE
