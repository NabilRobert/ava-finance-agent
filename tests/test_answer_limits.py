"""An answer's model requests are capped (ANSWER_LIMITS): a model that calls a tool
forever is stopped at the limit and recorded as a failed GENERATE step, rather than
calling and paying until the 30 s deadline."""

import json
from collections.abc import AsyncIterator

from pydantic_ai.messages import ModelMessage
from pydantic_ai.models.function import AgentInfo, DeltaToolCall, DeltaToolCalls, FunctionModel
from sqlalchemy import func, select

from ava.ask.agent import MAX_MODEL_REQUESTS, MAX_TOOL_CALLS
from ava.ask.answer import AskServices
from ava.metadata.tables import requests, steps
from tests.conftest import Databases
from tests.support.ava_client import add_person, ava_client, headers
from tests.support.scripted_model import services_with

MARCH = {"date_from": "2026-03-01", "date_to": "2026-03-31"}


def _calls_a_tool_forever(model_calls: list[int]) -> FunctionModel:
    async def stream(
        _messages: list[ModelMessage], _info: AgentInfo
    ) -> AsyncIterator[DeltaToolCalls]:
        model_calls.append(1)
        yield {0: DeltaToolCall(name="find_my_entries", json_args=json.dumps(MARCH))}

    return FunctionModel(stream_function=stream)


async def _ask(databases: Databases, services: AskServices) -> list[dict[str, object]]:
    user_id = await add_person(databases.app)
    async with ava_client(databases.app, services) as client:
        question = {"user_id": str(user_id), "question": "What did I pay in March?"}
        response = await client.post("/v1/questions", json=question, headers=headers())
    return [json.loads(line) for line in response.text.splitlines()]


async def test_a_model_calling_tools_forever_is_stopped_at_the_request_limit(
    databases: Databases,
) -> None:
    model_calls: list[int] = []

    events = await _ask(databases, services_with(_calls_a_tool_forever(model_calls)))

    assert len(model_calls) == MAX_MODEL_REQUESTS
    assert events[-1]["type"] == "error"


async def test_a_stopped_answer_is_recorded_as_a_failed_generate_step(
    databases: Databases,
) -> None:
    await _ask(databases, services_with(_calls_a_tool_forever([])))

    async with databases.owner.connect() as connection:
        status = await connection.scalar(select(requests.c.status))
        error = await connection.scalar(
            select(steps.c.error_type).where(steps.c.step_kind == "generate")
        )
        tool_steps = await connection.scalar(
            select(func.count()).select_from(steps).where(steps.c.step_kind == "find_entries")
        )
    assert (status, error) == ("failed", "model_error")
    assert tool_steps == MAX_TOOL_CALLS  # each request's call ran; the next request didn't
