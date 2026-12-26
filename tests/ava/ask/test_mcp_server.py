"""Ava's MCP tools: the owner comes only from a valid signed token in `_meta`."""

import inspect
import uuid
from datetime import UTC, date, datetime, timedelta

from ava.ask.delegation import META_KEY, TokenError, mint, verify
from ava.ask.tools import find_my_entries
from ava.content.tables import ledger_entries
from ava.metadata.records import Owner
from ava.metadata.vocabulary import OwnerKind

from ...conftest import Databases
from ...support.mcp_session import mcp_session

SECRET = b"s" * 32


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


def test_a_token_with_characters_beyond_ascii_is_refused_as_a_bad_token() -> None:
    # compare_digest raises TypeError on non-ASCII strings; it must still read as a bad token.
    try:
        verify(SECRET, "v1.x.\u00e9")
    except TokenError:
        return
    raise AssertionError("accepted, or failed with something other than TokenError")


async def test_a_tool_call_without_a_token_is_refused(databases: Databases) -> None:
    async with mcp_session(databases, SECRET) as session:
        result = await session.call_tool("find_my_entries", {})
    assert result.is_error


async def test_a_tool_call_sees_only_the_token_owners_entries(databases: Databases) -> None:
    me, other = uuid.uuid4(), uuid.uuid4()
    await _entry_for(databases, me)
    await _entry_for(databases, other)
    token = mint(SECRET, Owner(kind=OwnerKind.USER, owner_id=me))
    async with mcp_session(databases, SECRET) as session:
        result = await session.call_tool("find_my_entries", {}, meta={META_KEY: token})
    assert not result.is_error
    assert result.structured_content is not None
    assert len(result.structured_content["entries"]) == 1


async def test_over_mcp_the_entries_tool_is_described_as_in_process(databases: Databases) -> None:
    """The gateway's model reads the same steer for category questions (bug 128)."""
    async with mcp_session(databases, SECRET) as session:
        tools = {tool.name: tool for tool in (await session.list_tools()).tools}
    description = tools["find_my_entries"].description
    assert description == inspect.getdoc(find_my_entries)
    assert description is not None
    assert "search again with category set" in description
