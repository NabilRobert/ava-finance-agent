"""👍 and 👎 under the bot's answers (A7; bot/answers.py): a finished answer carries them, a
tap keeps the thumb in Yosan and ticks it, and a draft or a refusal gets none. An answer Yosan
no longer has for them says so, not "try again" (bug 150). A long answer
is cut to fit one message, or Telegram refuses the last edit that brings the thumbs."""

from collections.abc import AsyncGenerator
from pathlib import Path

import pytest
from aiogram.methods import AnswerCallbackQuery, EditMessageReplyMarkup
from sqlalchemy import delete, select

from ava.metadata.tables import feedback, requests
from ava.request.request_fields import MAX_MESSAGE_CHARS
from bot.cell import sendable
from bot.formatting import answer_text
from bot.lines_en import EN

from ..conftest import Databases
from ..support.bot_conversation import Conversation, talk_to_bot
from ..support.fake_telegram import last_buttons


@pytest.fixture
async def talk(databases: Databases, tmp_path: Path) -> AsyncGenerator[Conversation]:
    async with talk_to_bot(databases, tmp_path) as conversation:
        yield conversation


async def _approved(talk: Conversation) -> None:
    await talk.person.say("/start")
    await talk.person.tap(last_buttons(talk.session)[0])  # "I agree"
    await talk.set_up()


async def _kept_ratings(talk: Conversation) -> list[str]:
    async with talk.databases.owner.connect() as connection:
        rows = await connection.execute(select(feedback.c.rating))
    return [str(rating) for (rating,) in rows.all()]


async def test_an_answer_carries_a_thumbs_up_and_down(talk: Conversation) -> None:
    await _approved(talk)
    await talk.person.say("berapa pengeluaran bulan ini?")
    up, down = last_buttons(talk.session)
    assert up.startswith("rate:") and up.endswith(":up")
    assert down.endswith(":down")


async def test_a_tap_keeps_the_thumb_and_ticks_it(talk: Conversation) -> None:
    await _approved(talk)
    await talk.person.say("berapa pengeluaran bulan ini?")
    await talk.person.tap(last_buttons(talk.session)[1])  # 👎
    assert await _kept_ratings(talk) == ["down"]
    edits = [method for method in talk.session.sent if isinstance(method, EditMessageReplyMarkup)]
    assert edits[-1].reply_markup is not None
    labels = [button.text for button in edits[-1].reply_markup.inline_keyboard[0]]
    assert labels == ["👍", "✓ 👎"]
    toasts = [
        method.text for method in talk.session.sent if isinstance(method, AnswerCallbackQuery)
    ]
    assert toasts[-1] == EN.answer_rated


async def test_a_tap_on_an_answer_that_is_gone_says_it_cannot_be_rated(
    talk: Conversation,
) -> None:
    await _approved(talk)
    await talk.person.say("berapa pengeluaran bulan ini?")
    async with talk.databases.owner.begin() as connection:
        await connection.execute(delete(requests))
    await talk.person.tap(last_buttons(talk.session)[0])  # 👍
    toasts = [
        method.text for method in talk.session.sent if isinstance(method, AnswerCallbackQuery)
    ]
    assert toasts[-1] == EN.rating_gone
    assert await _kept_ratings(talk) == []


async def test_a_draft_gets_no_thumbs(talk: Conversation) -> None:
    await _approved(talk)
    await talk.person.say("kopi 35rb")
    assert not any(data.startswith("rate:") for data in last_buttons(talk.session))


def test_a_long_answer_fits_one_message_so_its_thumbs_can_follow() -> None:
    entries = "\n".join(f"- Kopi {day} | {day % 28 + 1} Dec | Rp35.000" for day in range(80))
    answer = answer_text(f"You spent **Rp2.800.000** on coffee:\n\n{entries}", EN)
    text = str(sendable(answer)["text"])
    assert len(text.encode("utf-16-le")) // 2 <= MAX_MESSAGE_CHARS  # Telegram counts UTF-16


@pytest.mark.parametrize(
    "answer",
    [
        "Kopi Rp35.000 di hari itu, lalu " * 200,  # one paragraph, no box at all
        "Ringkasan:\n\n"
        + "Kopi Rp35.000 di hari itu, lalu " * 200,  # one long paragraph after a heading
        "感" * 5000,  # one paragraph in Japanese
    ],
)
def test_an_answer_of_one_long_paragraph_fits_one_message(answer: str) -> None:
    text = str(sendable(answer_text(answer, EN))["text"])
    assert len(text.encode("utf-16-le")) // 2 <= MAX_MESSAGE_CHARS
