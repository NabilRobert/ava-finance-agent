"""A failed answer still counts what it cost (N1): the model calls made before it failed
were paid for, so `model_spend` and the generate step carry them, and the hard cap sees
them. Here the model asks for a tool on every call until the usage limit stops the run."""

import json
from collections.abc import AsyncIterator

from pydantic_ai.messages import ModelMessage
from pydantic_ai.models.function import AgentInfo, DeltaToolCall, DeltaToolCalls, FunctionModel
from sqlalchemy import func, select

from ava.content.tables import model_spend
from ava.metadata.tables import steps

from ...conftest import Databases
from ...support.ava_client import add_person, ava_client, headers
from ...support.scripted_model import services_with

MARCH = {"date_from": "2026-03-01", "date_to": "2026-03-31"}


def _calls_a_tool_every_time() -> FunctionModel:
    async def stream(
        _messages: list[ModelMessage], _info: AgentInfo
    ) -> AsyncIterator[DeltaToolCalls]:
        yield {0: DeltaToolCall(name="find_my_entries", json_args=json.dumps(MARCH))}

    return FunctionModel(stream_function=stream)


async def _ask(databases: Databases) -> list[dict[str, object]]:
    user_id = await add_person(databases.app)
    services = services_with(_calls_a_tool_every_time())
    async with ava_client(databases.app, services) as client:
        question = {"user_id": str(user_id), "question": "What did I pay for internet in March?"}
        response = await client.post("/v1/questions", json=question, headers=headers())
    return [json.loads(line) for line in response.text.splitlines()]


async def test_a_failed_answer_still_counts_what_its_model_calls_cost(
    databases: Databases,
) -> None:
    events = await _ask(databases)
    assert events[-1]["type"] == "error"
    async with databases.owner.connect() as connection:
        generate_cost = await connection.scalar(
            select(steps.c.estimated_cost_microusd).where(steps.c.step_kind == "generate")
        )
        spent = await connection.scalar(
            select(func.coalesce(func.sum(model_spend.c.spent_microusd), 0))
        )
    assert (generate_cost or 0) > 0
    assert (spent or 0) > 0
