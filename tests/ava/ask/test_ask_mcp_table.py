"""The entries table an answer fills in (`[[entries]]`) is filled over MCP as it is in
process (bug 26): find_my_entries' rows reach the answer's kept rows either way
(ask/tools.py: note_found), so the table and the grounding check see them."""

import json
import uuid
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from dataclasses import replace
from datetime import date

import httpx

from ava.ask.answer import AskServices
from ava.ask.mcp_server import build_mcp_server
from ava.ask.mcp_tools import gateway_toolset
from ava.ask.record import DoneEvent
from ava.content.tables import ledger_entries
from tests.conftest import Databases
from tests.support.ava_client import add_person, ava_client, headers
from tests.support.scripted_model import FakeEmbedder, scripted_model, services_with

SERVER_SECRET = b"s" * 32
SERVER_URL = "http://127.0.0.1:8001/mcp"
MARCH: dict[str, object] = {"date_from": "2026-03-01", "date_to": "2026-03-31"}


@asynccontextmanager
async def _over_mcp(databases: Databases, services: AskServices) -> AsyncGenerator[AskServices]:
    server = build_mcp_server(databases.app, FakeEmbedder(), SERVER_SECRET)
    app = server.streamable_http_app()
    async with (
        server.session_manager.run(),
        httpx.AsyncClient(transport=httpx.ASGITransport(app=app)) as http_client,
    ):
        toolset = gateway_toolset(SERVER_URL, None, SERVER_SECRET, http_client=http_client)
        yield replace(services, toolset=toolset)


async def _add_entry(databases: Databases, user_id: uuid.UUID) -> uuid.UUID:
    entry_id = uuid.uuid4()
    async with databases.owner.begin() as connection:
        await connection.execute(
            ledger_entries.insert().values(
                entry_id=entry_id,
                user_id=user_id,
                transaction_name="Internet bill",
                amount_minor=350000,
                currency="IDR",
                occurred_on=date(2026, 3, 12),
            )
        )
    return entry_id


async def _ask(databases: Databases, user_id: uuid.UUID, services: AskServices) -> DoneEvent:
    async with ava_client(databases.app, services) as client:
        question = {"user_id": str(user_id), "question": "List what I paid in March"}
        response = await client.post("/v1/questions", json=question, headers=headers())
    return json.loads(response.text.splitlines()[-1])


def _table_model() -> AskServices:
    return services_with(scripted_model(MARCH, lambda _results: "Here they are:\n[[entries]]"))


async def test_the_entries_table_is_filled_over_mcp(databases: Databases) -> None:
    user_id = await add_person(databases.app)
    entry_id = await _add_entry(databases, user_id)
    async with _over_mcp(databases, _table_model()) as over_mcp:
        done = await _ask(databases, user_id, over_mcp)
    assert f"[entry:{entry_id}]" in done["answer"], done["answer"]
    assert done["is_grounded"] is True


async def test_the_entries_table_is_filled_in_process(databases: Databases) -> None:
    user_id = await add_person(databases.app)
    entry_id = await _add_entry(databases, user_id)
    done = await _ask(databases, user_id, _table_model())
    assert f"[entry:{entry_id}]" in done["answer"], done["answer"]
    assert done["is_grounded"] is True
