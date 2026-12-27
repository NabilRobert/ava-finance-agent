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
from whatsapp.answers import Question, answer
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


async def _asked_twice(databases: Databases, written: str) -> tuple[str, str]:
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
        first = await answer(context, user_id, question, Voice("id"))
        again = await answer(context, user_id, question, Voice("id"))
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
