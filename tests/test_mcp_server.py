"""Ava's MCP tools: the owner comes only from a valid signed token in `_meta`."""

import asyncio
import uuid
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from datetime import UTC, date, datetime, timedelta

from mcp.client.session import ClientSession
from mcp.shared.memory import create_client_server_memory_streams

from ava.content.tables import ledger_entries
from ava.delegation import META_KEY, TokenError, mint, verify
from ava.mcp_server import build_mcp_server
from ava.metadata.records import Owner
from ava.metadata.vocabulary import OwnerKind
from tests.conftest import Databases
from tests.scripted_model import FakeEmbedder

SECRET = b"s" * 32


@asynccontextmanager
async def _session(databases: Databases) -> AsyncGenerator[ClientSession]:
    """An in-memory MCP session, as MCP-backbone's tests do (tests/test_key_scopes.py)."""
    lowlevel = build_mcp_server(databases.app, FakeEmbedder(), SECRET)._lowlevel_server  # pyright: ignore[reportPrivateUsage]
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


async def _entry_for(databases: Databases, user_id: uuid.UUID) -> None:
    async with databases.owner.begin() as connection:
        await connection.execute(
            ledger_entries.insert().values(
                entry_id=uuid.uuid4(),
                user_id=user_id,
                transaction_name="Rent",
                amount_minor=1000,
                currency="IDR",
                occurred_on=date(2026, 3, 1),
            )
        )


def test_a_token_names_its_owner() -> None:
    owner = Owner(kind=OwnerKind.USER, owner_id=uuid.uuid4())
    assert verify(SECRET, mint(SECRET, owner)) == owner


def test_an_altered_or_expired_token_is_refused() -> None:
    owner = Owner(kind=OwnerKind.USER, owner_id=uuid.uuid4())
    token = mint(SECRET, owner)
    forged = token[:-2] + ("AA" if not token.endswith("AA") else "BB")
    for bad, now in (
        (forged, None),
        (token, datetime.now(UTC) + timedelta(minutes=5)),
        (None, None),
    ):
        try:
            verify(SECRET, bad, now)
        except TokenError:
            continue
        raise AssertionError(f"accepted {bad!r}")


async def test_a_tool_call_without_a_token_is_refused(databases: Databases) -> None:
    async with _session(databases) as session:
        result = await session.call_tool("find_my_entries", {})
    assert result.is_error


async def test_a_tool_call_sees_only_the_token_owners_entries(databases: Databases) -> None:
    me, other = uuid.uuid4(), uuid.uuid4()
    await _entry_for(databases, me)
    await _entry_for(databases, other)
    token = mint(SECRET, Owner(kind=OwnerKind.USER, owner_id=me))
    async with _session(databases) as session:
        result = await session.call_tool("find_my_entries", {}, meta={META_KEY: token})
    assert not result.is_error
    assert result.structured_content is not None
    assert len(result.structured_content["entries"]) == 1
