"""The model's help tool (search_my_help, D124): it returns the asking context's whole help
page, in-process and over MCP, with no topic, no embedding and no model call of its own."""

import json
import uuid
from collections.abc import AsyncIterator
from pathlib import Path

import pytest
from mcp.types import RequestParamsMeta, TextContent
from pydantic_ai.messages import ModelMessage, ToolReturnPart
from pydantic_ai.models.function import AgentInfo, DeltaToolCall, DeltaToolCalls, FunctionModel
from sqlalchemy import select

from ava.ask.delegation import META_KEY, mint
from ava.ask.help_answers import AskContext
from ava.ask.help_pages import HELP_DIR, help_page
from ava.metadata.records import Owner
from ava.metadata.tables import steps
from ava.metadata.vocabulary import OwnerKind

from ...conftest import Databases
from ...support.ava_client import add_person, ava_client, headers
from ...support.mcp_session import mcp_session
from ...support.scripted_model import services_with, tool_results

SECRET = b"h" * 32
# The whole page reaches the model on every help call: 4,000 characters is about 1,000
# input tokens, under a tenth of a cent on gpt-5.4-mini, and twice today's longest page.
MAX_HELP_PAGE_CHARACTERS = 4_000
# Questions the router sends on to the agent: no fixed help answer covers them.
PERSONAL_QUESTION = "Any tips for spotting subscriptions?"
BUSINESS_QUESTION = "Any tips for keeping cash flow visible?"
CONTEXT_OF_OWNER: list[tuple[OwnerKind, AskContext]] = [
    (OwnerKind.USER, "personal"),
    (OwnerKind.BUSINESS, "business"),
]


def _reads_help_then_answers(seen: list[ToolReturnPart]) -> FunctionModel:
    async def stream(
        messages: list[ModelMessage], _info: AgentInfo
    ) -> AsyncIterator[str | DeltaToolCalls]:
        results = tool_results(messages)
        if not results:
            yield {0: DeltaToolCall(name="search_my_help", json_args=json.dumps({}))}
            return
        seen.extend(results)
        yield "Here is how."

    return FunctionModel(stream_function=stream)


async def _ask(databases: Databases, seen: list[ToolReturnPart], is_business: bool) -> None:
    business_id = uuid.uuid4() if is_business else None
    user_id = await add_person(databases.app, business_id)
    question = BUSINESS_QUESTION if is_business else PERSONAL_QUESTION
    body = {"user_id": str(user_id), "question": question}
    if business_id is not None:
        body["business_id"] = str(business_id)
    async with ava_client(databases.app, services_with(_reads_help_then_answers(seen))) as client:
        response = await client.post("/v1/questions", json=body, headers=headers())
    assert response.status_code == 200


async def test_the_help_tool_returns_the_whole_personal_page(databases: Databases) -> None:
    seen: list[ToolReturnPart] = []
    await _ask(databases, seen, is_business=False)
    [result] = seen
    assert result.tool_name == "search_my_help"
    assert result.content == help_page("personal")


async def test_a_business_question_gets_the_business_page(databases: Databases) -> None:
    seen: list[ToolReturnPart] = []
    await _ask(databases, seen, is_business=True)
    [result] = seen
    assert result.content == help_page("business")


async def test_the_help_tool_records_its_step_with_no_model_cost(databases: Databases) -> None:
    await _ask(databases, [], is_business=False)
    async with databases.owner.connect() as connection:
        step = (
            await connection.execute(
                select(steps.c.status, steps.c.model, steps.c.estimated_cost_microusd).where(
                    steps.c.step_kind == "search_help"
                )
            )
        ).one()
    assert step.status == "succeeded"
    assert step.model is None
    assert step.estimated_cost_microusd == 0


@pytest.mark.parametrize(("kind", "context"), CONTEXT_OF_OWNER)
async def test_over_mcp_the_tool_returns_the_owner_s_context_page(
    databases: Databases, kind: OwnerKind, context: AskContext
) -> None:
    owner = Owner(kind=kind, owner_id=uuid.uuid4())
    meta: RequestParamsMeta = {META_KEY: mint(SECRET, owner)}
    async with mcp_session(databases, SECRET) as session:
        result = await session.call_tool("search_my_help", {}, meta=meta)
    assert not result.is_error
    [content] = result.content
    assert isinstance(content, TextContent)
    assert content.text == help_page(context)


@pytest.mark.parametrize("page", sorted(HELP_DIR.glob("*.md")), ids=lambda page: page.stem)
def test_each_help_page_stays_small_enough_to_send_whole(page: Path) -> None:
    assert len(page.read_text(encoding="utf-8")) <= MAX_HELP_PAGE_CHARACTERS
