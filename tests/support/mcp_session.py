"""An in-memory MCP session with Yosan's tool server, for the tests that call its tools
directly (as MCP-backbone's tests do, tests/test_key_scopes.py there)."""

import asyncio
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from mcp.client.session import ClientSession
from mcp.shared.memory import create_client_server_memory_streams

from ava.ask.mcp_server import build_mcp_server
from tests.conftest import Databases
from tests.support.scripted_model import FakeEmbedder


@asynccontextmanager
async def mcp_session(databases: Databases, secret: bytes) -> AsyncGenerator[ClientSession]:
    server = build_mcp_server(databases.app, FakeEmbedder(), secret)
    lowlevel = server._lowlevel_server  # pyright: ignore[reportPrivateUsage]
    async with create_client_server_memory_streams() as (client_streams, server_streams):
        task = asyncio.ensure_future(
            lowlevel.run(
                *server_streams, lowlevel.create_initialization_options(), raise_exceptions=False
            )
        )
        try:
            async with ClientSession(*client_streams) as session:
                await session.initialize()
                yield session
        finally:
            task.cancel()
