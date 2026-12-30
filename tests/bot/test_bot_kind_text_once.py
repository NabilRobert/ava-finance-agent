"""The model's own kind text on Telegram (bug 251): Ava marks the done event, so the bot shows
the text once, as plain lines, with no thumbs; an answer that never ends with a done event
gets no thumbs either. Ava's side is tested in tests/ava/ask/test_kind_text_once.py; here the
bot's client hears scripted events. Made-up words."""

import uuid
from collections.abc import AsyncGenerator, AsyncIterator, Sequence
from pathlib import Path

import pytest
from aiogram.methods import EditMessageText, SendMessage
from aiogram.types import InlineKeyboardMarkup

from ava.ask.kind_line import kind_text
from ava_client import JsonObject

from ..conftest import Databases
from ..support.bot_conversation import Conversation, talk_to_bot

QUESTION = "semuanya terasa berat, apa yang harus aku lakukan?"
PLAIN = kind_text("plain", "id")
REQUEST_ID = str(uuid.UUID(int=1))  # any id: no thumb is ever sent here


@pytest.fixture
async def talk(databases: Databases, tmp_path: Path) -> AsyncIterator[Conversation]:
    async with talk_to_bot(databases, tmp_path) as conversation:
        await conversation.agree_and_set_up()
        yield conversation


def _answers_with(
    talk: Conversation, monkeypatch: pytest.MonkeyPatch, events: Sequence[JsonObject]
) -> None:
    async def scripted(*_args: object, **_kwargs: object) -> AsyncGenerator[JsonObject]:
        for event in events:
            yield event

    monkeypatch.setattr(talk.client, "ask", scripted)


def _has_buttons_since(talk: Conversation, start: int) -> bool:
    for method in talk.session.sent[start:]:
        is_message = isinstance(method, SendMessage | EditMessageText)
        if is_message and isinstance(method.reply_markup, InlineKeyboardMarkup):
            return True
    return False


async def test_a_marked_kind_text_shows_once_with_no_thumbs(
    talk: Conversation, monkeypatch: pytest.MonkeyPatch
) -> None:
    done: JsonObject = {
        "type": "done",
        "request_id": REQUEST_ID,
        "answer": PLAIN,
        "is_kind_text": True,
    }
    _answers_with(talk, monkeypatch, [{"type": "text", "text": f"{PLAIN}\n\n{PLAIN}"}, done])
    start = len(talk.session.sent)
    await talk.person.say(QUESTION)
    assert talk.seen()[-1] == PLAIN
    assert not _has_buttons_since(talk, start)


async def test_an_ordinary_answer_still_gets_thumbs(
    talk: Conversation, monkeypatch: pytest.MonkeyPatch
) -> None:
    done: JsonObject = {
        "type": "done",
        "request_id": REQUEST_ID,
        "answer": "Belum ada.",
    }
    _answers_with(talk, monkeypatch, [{"type": "text", "text": "Belum ada."}, done])
    start = len(talk.session.sent)
    await talk.person.say(QUESTION)
    assert _has_buttons_since(talk, start)


async def test_an_answer_with_no_done_event_gets_no_thumbs(
    talk: Conversation, monkeypatch: pytest.MonkeyPatch
) -> None:
    _answers_with(talk, monkeypatch, [{"type": "text", "text": "Pengeluaranmu "}])
    start = len(talk.session.sent)
    await talk.person.say(QUESTION)
    assert not _has_buttons_since(talk, start)
