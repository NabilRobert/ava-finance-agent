"""Ava's own loop over MCP: owner tokens in `_meta`, steps recorded, answers grounded (D11).

The server runs in-process and is reached over real streamable HTTP, so the
client side is exactly what runs behind mcp-gateway.
"""

import json
import uuid
from collections.abc import AsyncGenerator, AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import replace
from datetime import UTC, date, datetime

import httpx
import pytest
from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from pydantic_ai.messages import ModelMessage, ToolReturnPart
from pydantic_ai.models.function import AgentInfo, DeltaToolCall, DeltaToolCalls, FunctionModel
from sqlalchemy import select

from ava.ask.answer import AskServices
from ava.ask.mcp_server import build_mcp_server
from ava.ask.mcp_tools import GATEWAY_INJECTION_NOTICE, gateway_toolset
from ava.content.tables import attachments, ledger_entries
from ava.metadata.tables import requests, steps
from ava.metadata.vocabulary import OwnerKind

from ...conftest import Databases
from ...support.ava_client import add_person, ava_client, headers
from ...support.scripted_model import (
    found_entries,
    scripted_model,
    services_with,
    tool_results,
)

SERVER_SECRET = b"s" * 32
# The MCP server refuses other hosts (DNS-rebinding protection), so the test uses loopback.
SERVER_URL = "http://127.0.0.1:8001/mcp"
MARCH: dict[str, object] = {"date_from": "2026-03-01", "date_to": "2026-03-31"}


@asynccontextmanager
async def _over_mcp(
    databases: Databases,
    services: AskServices,
    client_secret: bytes = SERVER_SECRET,
    server: MCPServer | None = None,
) -> AsyncGenerator[AskServices]:
    server = server or build_mcp_server(databases.app, SERVER_SECRET)
    app = server.streamable_http_app()
    async with (
        server.session_manager.run(),
        httpx.AsyncClient(transport=httpx.ASGITransport(app=app)) as http_client,
    ):
        toolset = gateway_toolset(SERVER_URL, None, client_secret, http_client=http_client)
        yield replace(services, toolset=toolset)


async def _add_entry(
    databases: Databases, user_id: uuid.UUID, occurred_on: date = date(2026, 3, 12)
) -> uuid.UUID:
    entry_id = uuid.uuid4()
    async with databases.owner.begin() as connection:
        await connection.execute(
            ledger_entries.insert().values(
                entry_id=entry_id,
                user_id=user_id,
                transaction_name="Internet bill",
                amount_minor=350000,
                currency="IDR",
                occurred_on=occurred_on,
            )
        )
    return entry_id


def _cite_everything(results: list[ToolReturnPart]) -> str:
    entry_ids = [entry["entry_id"] for entry in found_entries(results)]
    return "You paid 350,000 IDR " + " ".join(f"[entry:{entry_id}]" for entry_id in entry_ids)


async def _ask(
    databases: Databases, user_id: uuid.UUID, services: AskServices
) -> dict[str, object]:
    async with ava_client(databases.app, services) as client:
        question = {
            "user_id": str(user_id),
            "question": "What did I pay for internet before April?",
        }
        response = await client.post("/v1/questions", json=question, headers=headers())
    return json.loads(response.text.splitlines()[-1])


async def _generate_error(databases: Databases) -> str | None:
    async with databases.owner.connect() as connection:
        return await connection.scalar(
            select(steps.c.error_type).where(steps.c.step_kind == "generate")
        )


async def _failed_step(databases: Databases) -> tuple[str | None, str | None]:
    async with databases.owner.connect() as connection:
        row = (
            await connection.execute(
                select(steps.c.step_kind, steps.c.error_type).where(steps.c.status == "failed")
            )
        ).first()
    return (row[0], row[1]) if row else (None, None)


async def test_an_answer_over_mcp_cites_entries_and_records_the_tool_step(
    databases: Databases,
) -> None:
    user_id = await add_person(databases.app)
    entry_id = await _add_entry(databases, user_id)
    services = services_with(scripted_model(MARCH, _cite_everything))
    async with _over_mcp(databases, services) as over_mcp:
        done = await _ask(databases, user_id, over_mcp)
    assert (done["is_grounded"], done["citations"]) == (True, [str(entry_id)])
    async with databases.owner.connect() as connection:
        kinds = set((await connection.scalars(select(steps.c.step_kind))).all())
        assert await connection.scalar(select(requests.c.status)) == "succeeded"
    assert "find_entries" in kinds


async def test_a_left_over_quoted_over_mcp_counts_as_a_figure_from_the_tools(
    databases: Databases,
) -> None:
    # Rp1.000.000 in, Rp350.000 out: Rp650.000 is only in left_over, which must cross MCP and
    # be counted, so the uncited figure shows no warning (D122).
    user_id = await add_person(databases.app)
    await _add_entry(databases, user_id)
    async with databases.owner.begin() as connection:
        await connection.execute(
            ledger_entries.insert().values(
                entry_id=uuid.uuid4(),
                user_id=user_id,
                transaction_name="Gaji",
                amount_minor=1_000_000,
                currency="IDR",
                occurred_on=date(2026, 3, 1),
                direction="income",
            )
        )
    quoted = scripted_model(MARCH, lambda _results: "Sisa uangmu Rp650.000.")
    async with _over_mcp(databases, services_with(quoted)) as over_mcp:
        done = await _ask(databases, user_id, over_mcp)
    assert done["is_grounded"] is True


async def test_the_token_reads_only_the_asking_owners_entries(databases: Databases) -> None:
    owner_of_entry = await add_person(databases.app)
    await _add_entry(databases, owner_of_entry)
    someone_else = await add_person(databases.app)
    services = services_with(scripted_model(MARCH, _cite_everything))
    async with _over_mcp(databases, services) as over_mcp:
        done = await _ask(databases, someone_else, over_mcp)
    assert (done["type"], done["citations"]) == ("done", [])
    assert await _failed_step(databases) == ("find_entries", "empty_retrieval")


async def test_a_token_the_server_cannot_verify_fails_the_tool_step(
    databases: Databases,
) -> None:
    user_id = await add_person(databases.app)
    await _add_entry(databases, user_id)
    services = services_with(scripted_model(MARCH, _cite_everything))
    async with _over_mcp(databases, services, client_secret=b"x" * 32) as over_mcp:
        done = await _ask(databases, user_id, over_mcp)
    assert done["type"] == "error"
    assert await _failed_step(databases) == ("find_entries", "tool_error")
    assert await _generate_error(databases) == "tool_error"  # the answer stops, not guesses


async def _add_photo(databases: Databases, user_id: uuid.UUID, entry_id: uuid.UUID) -> uuid.UUID:
    attachment_id = uuid.uuid4()
    async with databases.owner.begin() as connection:
        await connection.execute(
            attachments.insert().values(
                attachment_id=attachment_id,
                request_id=uuid.uuid4(),
                entry_id=entry_id,
                owner_kind=OwnerKind.USER,
                owner_id=user_id,
                document_type="receipt",
                media_type="image/webp",
                size_bytes=1,
                created_at=datetime.now(UTC),
            )
        )
    return attachment_id


def _asks_photos_for(entry_ids: list[uuid.UUID], noise: tuple[str, ...] = ()) -> FunctionModel:
    """Finds March's entries, asks for photos of `entry_ids` (and any `noise` the model made
    up), then answers citing them."""

    async def stream(
        messages: list[ModelMessage], _info: AgentInfo
    ) -> AsyncIterator[str | DeltaToolCalls]:
        results = tool_results(messages)
        if not results:
            yield {0: DeltaToolCall(name="find_my_entries", json_args=json.dumps(MARCH))}
        elif len(results) == 1:
            asked = [*noise, *(str(entry_id) for entry_id in entry_ids)]
            arguments = json.dumps({"entry_ids": asked})
            yield {0: DeltaToolCall(name="list_photos", json_args=arguments)}
        else:
            yield _cite_everything(results[:1])

    return FunctionModel(stream_function=stream)


@pytest.mark.parametrize("path", ["in_process", "over_mcp"])
async def test_photos_are_listed_only_for_entries_the_answer_retrieved(
    databases: Databases, path: str
) -> None:
    user_id = await add_person(databases.app)
    march = await _add_entry(databases, user_id)
    april = await _add_entry(databases, user_id, occurred_on=date(2026, 4, 2))
    march_photo = await _add_photo(databases, user_id, march)
    await _add_photo(databases, user_id, april)
    services = services_with(_asks_photos_for([march, april]))
    if path == "in_process":
        done = await _ask(databases, user_id, services)
    else:
        async with _over_mcp(databases, services) as over_mcp:
            done = await _ask(databases, user_id, over_mcp)
    assert done["photos"] == [str(march_photo)]


@pytest.mark.parametrize("path", ["in_process", "over_mcp"])
async def test_an_id_the_model_made_up_is_skipped_not_fatal(
    databases: Databases, path: str
) -> None:
    user_id = await add_person(databases.app)
    march = await _add_entry(databases, user_id)
    photo = await _add_photo(databases, user_id, march)
    services = services_with(_asks_photos_for([march], noise=("entry-12", "")))
    if path == "in_process":
        done = await _ask(databases, user_id, services)
    else:
        async with _over_mcp(databases, services) as over_mcp:
            done = await _ask(databases, user_id, over_mcp)
    assert done["photos"] == [str(photo)]


def _blocking_gateway() -> MCPServer:
    """Stands in for mcp-gateway blocking an output, with the gateway's own notice."""
    server = MCPServer("blocking-gateway")

    @server.tool()
    async def find_my_entries(date_from: str, date_to: str) -> str:  # noqa: ARG001 -- the real tool's arguments
        raise ToolError(
            f"The gateway withheld this tool output because it {GATEWAY_INJECTION_NOTICE}."
        )

    return server


async def test_an_output_the_gateway_blocks_is_recorded_as_injection_blocked(
    databases: Databases,
) -> None:
    user_id = await add_person(databases.app)
    services = services_with(scripted_model(MARCH, _cite_everything))
    async with _over_mcp(databases, services, server=_blocking_gateway()) as over_mcp:
        done = await _ask(databases, user_id, over_mcp)
    assert done["type"] == "error"
    assert await _failed_step(databases) == ("find_entries", "injection_blocked")
    assert await _generate_error(databases) == "injection_blocked"  # the answer stops
