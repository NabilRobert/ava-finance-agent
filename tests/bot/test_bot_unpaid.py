"""Telegram for someone frozen for not paying (D160). Ava's
refusal is made up here, so these tests are about what the bot does with it."""

from collections.abc import AsyncGenerator
from pathlib import Path

import pytest

from ava.ask.kind_line import kind_line_text
from ava.request.json_types import JsonObject
from ava_client import AvaClient
from bot.frozen import Frozen, InChat

from ..conftest import Databases
from ..support.bot_conversation import Conversation, talk_to_bot

FROZEN_LINE = Frozen("2027-03-08", "2027-04-07").line(InChat("en", "telegram"))
WEB_URL = "http://127.0.0.1:8080"


async def _refuses(*_: object, **__: object) -> JsonObject:
    days: JsonObject = {"frozen_on": "2027-03-08", "deleted_on": "2027-04-07"}
    return {"status": "refused", "reason": "unpaid", **days}


@pytest.fixture
async def talk(databases: Databases, tmp_path: Path) -> AsyncGenerator[Conversation]:
    async with talk_to_bot(databases, tmp_path, is_paying=True) as conversation:
        yield conversation


@pytest.fixture
async def frozen(talk: Conversation, monkeypatch: pytest.MonkeyPatch) -> Conversation:
    await talk.agree_and_set_up()
    monkeypatch.setattr(AvaClient, "draft", _refuses)
    return talk


@pytest.mark.parametrize("text", ["kopi 35rb", "how much did I spend?", "hi"])
async def test_an_entry_or_a_question_gets_the_one_frozen_reply(
    frozen: Conversation, text: str
) -> None:
    before = len(frozen.seen())
    await frozen.person.say(text)
    assert frozen.seen()[before:] == [FROZEN_LINE]


async def test_asking_about_the_plan_still_works(frozen: Conversation) -> None:
    await frozen.person.say("plan")
    assert FROZEN_LINE not in frozen.seen()
    assert "Pribadi" in frozen.seen()[-1]


async def test_someone_in_distress_gets_the_kind_line_first(frozen: Conversation) -> None:
    before = len(frozen.seen())
    await frozen.person.say("aku mau bunuh diri")
    assert frozen.seen()[before] == kind_line_text("aku mau bunuh diri", "en")
