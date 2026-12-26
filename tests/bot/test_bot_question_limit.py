"""Telegram tells a question past Ask's limit that it is too long, as WhatsApp does (bug 127).

A Telegram message may hold 4,096 characters, Ask takes 2,000 (MAX_QUESTION_CHARS). The
question between the two used to reach Ava's Ask, which refused it with a 422, and the
person heard only "try again"; both chats now say the same fixed "too long" line.
"""

from collections.abc import AsyncGenerator
from pathlib import Path

import pytest

from ava.request.request_fields import MAX_QUESTION_CHARS
from bot.lines_en import EN
from bot.report_lines import report_lines_in

from ..conftest import Databases
from ..support.bot_conversation import Conversation, talk_to_bot

QUESTION_WORDS = "kenapa pengeluaranku naik terus "  # no amount: read as a question
TOO_LONG_A_QUESTION = report_lines_in("en").too_long.format(limit=MAX_QUESTION_CHARS)


def _question_of_length(length: int) -> str:
    return (QUESTION_WORDS * (length // len(QUESTION_WORDS) + 1))[:length]


@pytest.fixture
async def talk(databases: Databases, tmp_path: Path) -> AsyncGenerator[Conversation]:
    async with talk_to_bot(databases, tmp_path) as conversation:
        await conversation.agree_and_set_up()
        yield conversation


async def test_a_question_past_asks_limit_is_told_it_is_too_long(talk: Conversation) -> None:
    await talk.person.say(_question_of_length(MAX_QUESTION_CHARS + 1))
    assert talk.seen()[-1] == TOO_LONG_A_QUESTION
    assert EN.answer_failed not in talk.seen()


async def test_a_question_of_exactly_asks_limit_is_answered(talk: Conversation) -> None:
    await talk.person.say(_question_of_length(MAX_QUESTION_CHARS))
    assert talk.seen()[-1] == "You have 0 entries."
