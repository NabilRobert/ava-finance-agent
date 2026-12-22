"""The model's help-search tool (search_my_help): it returns the asking context's help,
and records a search_help step with the embedding it cost."""

import json
from collections.abc import AsyncIterator

from pydantic import TypeAdapter
from pydantic_ai.messages import ModelMessage, ToolReturnPart
from pydantic_ai.models.function import AgentInfo, DeltaToolCall, DeltaToolCalls, FunctionModel
from sqlalchemy import select

from ava.ask.help_index import rebuild_help_index
from ava.content.tables import help_chunks
from ava.metadata.tables import steps
from tests.conftest import Databases
from tests.support.ava_client import add_person, ava_client, headers
from tests.support.scripted_model import FakeEmbedder, services_with, tool_results

EMBEDDING_MODEL = "text-embedding-3-small"  # what services_with sets


# search_my_help returns a list of help texts; pydantic-ai types a result as any JSON value.
_HELP_FOUND = TypeAdapter(list[str])


def _searches_help_then_answers(seen: list[ToolReturnPart]) -> FunctionModel:
    async def stream(
        messages: list[ModelMessage], _info: AgentInfo
    ) -> AsyncIterator[str | DeltaToolCalls]:
        results = tool_results(messages)
        if not results:
            args = json.dumps({"topic": "how do I delete my data"})
            yield {0: DeltaToolCall(name="search_my_help", json_args=args)}
            return
        seen.extend(results)
        yield "Here is how."

    return FunctionModel(stream_function=stream)


async def _ask_personal(databases: Databases, seen: list[ToolReturnPart]) -> None:
    await rebuild_help_index(databases.app, FakeEmbedder(), EMBEDDING_MODEL, cap_usd=3)
    user_id = await add_person(databases.app)
    services = services_with(_searches_help_then_answers(seen))
    async with ava_client(databases.app, services) as client:
        question = {"user_id": str(user_id), "question": "How do I delete my data?"}
        response = await client.post("/v1/questions", json=question, headers=headers())
    assert response.status_code == 200


async def test_the_help_tool_returns_the_personal_help_to_a_personal_question(
    databases: Databases,
) -> None:
    seen: list[ToolReturnPart] = []
    await _ask_personal(databases, seen)
    [result] = seen
    assert result.tool_name == "search_my_help"
    found = _HELP_FOUND.validate_python(result.content)
    assert found  # some help came back
    async with databases.owner.connect() as connection:
        personal = set(
            (
                await connection.execute(
                    select(help_chunks.c.body).where(help_chunks.c.context == "personal")
                )
            ).scalars()
        )
    assert set(found) <= personal


async def test_the_help_tool_records_its_step_and_the_embedding_it_cost(
    databases: Databases,
) -> None:
    await _ask_personal(databases, [])
    async with databases.owner.connect() as connection:
        step = (
            await connection.execute(
                select(steps.c.status, steps.c.model, steps.c.input_tokens).where(
                    steps.c.step_kind == "search_help"
                )
            )
        ).one()
    assert step.status == "succeeded"
    assert step.model == EMBEDDING_MODEL
    assert step.input_tokens > 0
