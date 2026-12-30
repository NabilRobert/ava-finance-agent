"""The bot speaks the person's Telegram language: Japanese, Indonesian or English (D41)."""

import re
from collections.abc import AsyncGenerator
from dataclasses import fields
from pathlib import Path

import pytest

from bot.answers import _final_text, _Streamed  # pyright: ignore[reportPrivateUsage]
from bot.frozen import InChat
from bot.language import LANGUAGES
from bot.layout import welcome
from bot.lines_en import EN
from bot.lines_id import ID
from bot.lines_ja import JA
from bot.replies import LINES

from ..conftest import Databases
from ..support.bot_conversation import Conversation, has_in_order, is_saved_card, talk_to_bot
from ..support.fake_telegram import last_buttons

SLOT = re.compile(r"\{(\w+)\}")


@pytest.fixture
async def talk(databases: Databases, tmp_path: Path) -> AsyncGenerator[Conversation]:
    async with talk_to_bot(databases, tmp_path) as conversation:
        yield conversation


async def _approved_in(talk: Conversation, language_code: str) -> None:
    talk.person.user = talk.person.user.model_copy(update={"language_code": language_code})
    await talk.person.say("/start")
    await talk.person.tap(last_buttons(talk.session)[0])  # the agreement's Accept
    await talk.set_up()


def test_every_language_fills_every_line_with_the_same_slots() -> None:
    for lines in (ID, JA):
        for field in fields(EN):
            english, translated = getattr(EN, field.name), getattr(lines, field.name)
            if isinstance(english, str):
                assert set(SLOT.findall(translated)) == set(SLOT.findall(english)), field.name
    assert set(LINES) == set(LANGUAGES)


def test_every_language_has_the_same_commands_in_the_same_order() -> None:
    names = [name for name, _ in EN.commands]
    assert [name for name, _ in ID.commands] == names
    assert [name for name, _ in JA.commands] == names


@pytest.mark.usefixtures("japanese_on")
async def test_a_japanese_telegram_is_welcomed_and_helped_in_japanese(talk: Conversation) -> None:
    await _approved_in(talk, "ja")
    await talk.person.say("/start")
    await talk.person.say("/help")
    assert talk.seen()[-2] == welcome(JA).as_kwargs()["text"]
    assert talk.seen()[-1].startswith(JA.help_intro)


async def test_an_indonesian_telegram_drafts_and_saves_in_indonesian(talk: Conversation) -> None:
    await _approved_in(talk, "id")
    await talk.person.say("kopi 35rb")
    assert has_in_order(talk.seen()[-1], "Simpan?\n", "kopi", "Rp35.000", "Pengeluaran · Makan")
    await talk.person.tap(last_buttons(talk.session)[0])
    assert is_saved_card(talk.seen()[-1], "Tersimpan", "kopi", "Rp35.000", "Pengeluaran · Makan")


async def test_any_other_telegram_language_gets_english(talk: Conversation) -> None:
    await _approved_in(talk, "pt-br")
    await talk.person.say("/start")
    assert talk.seen()[-1] == welcome(EN).as_kwargs()["text"]


def test_a_question_in_another_language_gets_the_fixed_line_in_the_person_s() -> None:
    streamed = _Streamed.__new__(_Streamed)
    streamed.pieces = []
    refusal: dict[str, object] = {"status": "refused", "reason": "unsupported_language"}
    japanese = _final_text(streamed, refusal, JA, InChat("ja", "telegram"))
    assert japanese.as_kwargs()["text"] == JA.other_language
    english = _final_text(streamed, refusal, EN, InChat("en", "telegram"))
    assert english.as_kwargs()["text"] == EN.other_language


@pytest.mark.usefixtures("japanese_on")
async def test_a_german_question_on_telegram_gets_the_fixed_line(talk: Conversation) -> None:
    await _approved_in(talk, "ja")
    await talk.person.say("Wie viel habe ich diesen Monat für Kaffee ausgegeben?")
    assert talk.seen()[-1] == JA.other_language
