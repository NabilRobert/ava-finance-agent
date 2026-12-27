"""A question asked again with the same message key (WAHA's retry) gets the first answer back
from Ava, and keeps the warning that answer carried when it cited nothing it found (bug
hunt 115)."""

import uuid
from collections.abc import AsyncIterator
from datetime import UTC, datetime

from pydantic_ai.messages import ModelMessage
from pydantic_ai.models.function import AgentInfo, FunctionModel

from ava.ask.grounding import UNGROUNDED_WARNINGS
from ava_client import AvaClient
from whatsapp.answers import Question, answer, repeated_answer
from whatsapp.context import ChatContext, Voice
from whatsapp.gateway import IncomingMessage

from ..conftest import Databases
from ..support.ava_client import CALLER_KEY, ava_client
from ..support.scripted_model import services_with
from ..support.whatsapp_fixtures import WEB_URL, FakeWaha, gateway_for, new_message_id
from ..support.whatsapp_people import ready_person

QUESTION = "berapa pengeluaranku buat kopi bulan ini?"
# Its first words: the answer's layout wraps the rest across lines.
WARNING = " ".join(UNGROUNDED_WARNINGS["id"].split()[:4])


async def _asked_twice(
    databases: Databases, written: str, voice: Voice | None = None
) -> tuple[str, str]:
    async def stream(_messages: list[ModelMessage], _info: AgentInfo) -> AsyncIterator[str]:
        yield written

    user_id = str(await ready_person(databases.app, telegram_user_id=None))
    message = IncomingMessage(new_message_id(), "628120000031@c.us", QUESTION, datetime.now(UTC))
    question = Question(QUESTION, message.request_key("ask"), message.chat_id)
    async with ava_client(
        databases.app, services_with(FunctionModel(stream_function=stream))
    ) as http:
        client = AvaClient(http, CALLER_KEY, "whatsapp")
        context = ChatContext(client, gateway_for(FakeWaha()), WEB_URL)
        first = await answer(context, user_id, question, voice or Voice("id"))
        again = await answer(context, user_id, question, voice or Voice("id"))
    return first, again


async def test_a_repeated_ungrounded_answer_keeps_its_warning(databases: Databases) -> None:
    cites_nothing_found = f"Kamu belanja Rp 50.000 [entry:{uuid.uuid4()}]."
    first, again = await _asked_twice(databases, cites_nothing_found)
    assert WARNING in first
    assert again == first


async def test_a_repeated_grounded_answer_gets_no_warning(databases: Databases) -> None:
    first, again = await _asked_twice(databases, "Pengeluaranmu bulan ini belum ada.")
    assert WARNING not in again
    assert again == first


async def test_a_repeat_warns_in_the_question_s_language_under_a_bare_figure(
    databases: Databases,
) -> None:
    # The person reads English, but asked in Indonesian, and the answer has no words (D122).
    first, again = await _asked_twice(databases, "Rp6.500.000", Voice("en"))
    assert WARNING in first
    assert again == first


def test_a_repeat_from_before_the_language_was_kept_takes_the_question_s() -> None:
    done = {"type": "done", "answer": "Rp6.500.000", "is_grounded": False}
    shown = repeated_answer(done, QUESTION, Voice("en"))
    assert shown == ["Rp6.500.000", UNGROUNDED_WARNINGS["id"]]


def test_a_repeat_warns_in_the_language_ava_named_for_the_question() -> None:
    done = {"type": "done", "answer": "Rp6.500.000", "is_grounded": False, "language": "ja"}
    shown = repeated_answer(done, QUESTION, Voice("en"))
    assert shown == ["Rp6.500.000", UNGROUNDED_WARNINGS["ja"]]
