"""Refusals on WhatsApp (D69) read as the bot's: Ask's from the bot's one table
(`bot.answers.refusal_line`), and an entry's from Ava's limits and gates. A unit test, since
reaching Ava's real limit takes more replies than the 20-a-minute send window allows."""

from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from typing import cast

import pytest

from whatsapp.answers import Question, answer
from whatsapp.chat_state import ChatState
from whatsapp.context import ChatContext, voice_for
from whatsapp.drafts import drop, shown_draft
from whatsapp.name_wait import Sent
from whatsapp.waha import WahaGateway

from ..support.whatsapp_fixtures import FakeWaha, gateway_for

CHAT = "628120000031@c.us"


@dataclass
class RefusingAva:
    reason: str

    async def ask(self, *_: object, **__: object) -> AsyncIterator[dict[str, object]]:
        yield {"type": "refused", "reason": self.reason}

    async def draft(self, *_: object, **__: object) -> dict[str, object]:
        return {"status": "refused", "reason": self.reason}


@dataclass
class Context:
    client: RefusingAva
    state: ChatState = field(default_factory=ChatState)
    gateway: WahaGateway = field(default_factory=lambda: gateway_for(FakeWaha()))


@pytest.mark.parametrize(
    ("reason", "line"),
    [
        ("rate_limited", "slow_down"),
        ("awaiting_approval", "still_waiting"),
        ("unsupported_language", "other_language"),
        ("budget_exhausted", "questions_tomorrow"),  # D65: today's slice is used
        ("daily_limit", "questions_tomorrow"),  # D66: the person's 30 for today
        ("frozen", "frozen"),  # D102: paused at their request
        ("provider_limit", "provider_resting"),  # D115: the provider's spend limit
        ("something_new", "answer_failed"),
    ],
)
async def test_a_refused_question_gets_the_bots_line_for_its_reason(reason: str, line: str) -> None:
    voice = voice_for("en")
    context = cast(ChatContext, Context(RefusingAva(reason)))
    refused = await answer(context, "person", Question("how much on coffee?", "key", CHAT), voice)
    assert refused == getattr(voice.bot, line)


class OutOfCreditAva:
    """Ava when the provider refused mid-answer for spend or credit (D115)."""

    async def ask(self, *_: object, **__: object) -> AsyncIterator[dict[str, object]]:
        yield {"type": "error", "request_id": "request-1", "reason": "provider_limit"}


@dataclass
class OutOfCreditContext:
    client: OutOfCreditAva
    state: ChatState = field(default_factory=ChatState)
    gateway: WahaGateway = field(default_factory=lambda: gateway_for(FakeWaha()))


async def test_an_answer_the_provider_refused_for_credit_says_yosan_is_resting() -> None:
    voice = voice_for("id")
    context = cast(ChatContext, OutOfCreditContext(OutOfCreditAva()))
    said = await answer(context, "person", Question("kopi bulan ini?", "key", CHAT), voice)
    assert said == voice.bot.provider_resting != voice.bot.answer_failed


@pytest.mark.parametrize(
    ("reason", "line"),
    [
        ("rate_limited", "slow_down"),
        ("awaiting_approval", "still_waiting"),
        ("frozen", "frozen"),  # D102: paused at their request
    ],
)
def test_a_refused_entry_gets_the_bots_line_for_its_reason(reason: str, line: str) -> None:
    voice = voice_for("en")
    context = cast(ChatContext, Context(RefusingAva(reason)))
    refused = {"status": "refused", "reason": reason}
    assert shown_draft(context, "person", refused, voice, Sent()) == [getattr(voice.bot, line)]


async def test_batal_with_no_card_open_for_a_frozen_person_says_they_are_paused() -> None:
    voice = voice_for("en")
    context = cast(ChatContext, Context(RefusingAva("frozen")))
    assert await drop(context, "person", voice, "whatsapp:draft:key") == [
        voice.bot.frozen
    ]  # not "nothing open"


def test_any_other_422_from_ava_gets_a_reply_not_silence() -> None:
    """FastAPI's validation answer names no status: the person still hears that nothing was
    saved (bug hunt 115)."""
    voice = voice_for("id")
    context = cast(ChatContext, Context(RefusingAva("any")))
    refused = {"detail": [{"type": "string_too_long", "loc": ["body", "text"]}]}
    assert shown_draft(context, "person", refused, voice, Sent()) == [voice.own.not_read]
