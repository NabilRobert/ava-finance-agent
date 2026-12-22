"""One deadline for the whole answer: a model that never finishes fails as a timeout (N7)."""

import asyncio
import json
import uuid
from collections.abc import AsyncIterator

import pytest
from pydantic_ai.messages import ModelMessage
from pydantic_ai.models.function import AgentInfo, DeltaToolCall, DeltaToolCalls, FunctionModel

from ava.ask import answer as ask
from ava.ask.answer import Question, answer_stream, prepare
from ava.ask.record import AnswerEvent
from ava.gates import Admission
from tests.ava.ask.test_ask_failures import QUESTION, generate_outcome
from tests.conftest import Databases
from tests.support.ava_client import CALLER_KEY, add_person
from tests.support.scripted_model import services_with

SHORT_DEADLINE_SECONDS = 0.3


def _never_stops_talking() -> FunctionModel:
    """A small model looping on words: bytes keep coming, so the client's timeout never fires."""

    async def stream(_messages: list[ModelMessage], _info: AgentInfo) -> AsyncIterator[str]:
        while True:
            yield "and "
            await asyncio.sleep(0.01)

    return FunctionModel(stream_function=stream)


def _never_stops_calling_tools() -> FunctionModel:
    """Calls a tool, then another, and never answers."""

    async def stream(
        _messages: list[ModelMessage], _info: AgentInfo
    ) -> AsyncIterator[DeltaToolCalls]:
        await asyncio.sleep(0.05)
        yield {0: DeltaToolCall(name="find_my_entries", json_args=json.dumps({}))}

    return FunctionModel(stream_function=stream)


async def _answer(databases: Databases, model: FunctionModel) -> list[AnswerEvent]:
    user_id = await add_person(databases.app)
    services = services_with(model)
    admission = Admission(CALLER_KEY, str(uuid.uuid4()), user_id, None)
    prepared = await prepare(databases.app, Question(admission, QUESTION), services)
    assert not isinstance(prepared, dict)
    return [event async for event in answer_stream(databases.app, prepared, services, QUESTION)]


@pytest.fixture(autouse=True)
def short_deadline(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(ask, "ANSWER_DEADLINE_SECONDS", SHORT_DEADLINE_SECONDS)


async def test_an_answer_that_never_ends_fails_as_a_timeout(databases: Databases) -> None:
    events = await asyncio.wait_for(_answer(databases, _never_stops_talking()), timeout=5)
    assert events[-1]["type"] == "error"
    assert await generate_outcome(databases) == ("failed", "timeout")


async def test_tool_calls_that_never_end_fail_as_a_timeout(databases: Databases) -> None:
    events = await asyncio.wait_for(_answer(databases, _never_stops_calling_tools()), timeout=5)
    assert events[-1]["type"] == "error"
    assert await generate_outcome(databases) == ("failed", "timeout")
