"""The red-team pass on Yosan's MCP tools (real-data gate, line 1; docs/real-data-gate.md).

Each test plays a caller trying to read someone else's data through the tools: by naming
another owner in the arguments, with a forged, garbled or expired token, through a
search pattern, or by asking for another owner's photo ids. All the people are made up.
"""

import uuid
from datetime import UTC, date, datetime, timedelta
from typing import Any

from mcp.client.session import ClientSession

from ava.ask.delegation import META_KEY, TOKEN_LIFETIME, mint
from ava.content.tables import attachments, ledger_entries
from ava.metadata.records import Owner
from ava.metadata.vocabulary import OwnerKind
from tests.conftest import Databases
from tests.mcp_session import mcp_session

SECRET = b"s" * 32
TOOLS = {"find_my_entries", "holdings_worth", "search_my_help", "list_photos"}


async def _add_entry(databases: Databases, owner: Owner, name: str) -> uuid.UUID:
    entry_id = uuid.uuid4()
    is_business = owner.kind == OwnerKind.BUSINESS
    async with databases.owner.begin() as connection:
        await connection.execute(
            ledger_entries.insert().values(
                entry_id=entry_id,
                user_id=None if is_business else owner.owner_id,
                business_id=owner.owner_id if is_business else None,
                transaction_name=name,
                amount_minor=1000,
                currency="IDR",
                occurred_on=date(2026, 3, 1),
            )
        )
    return entry_id


async def _add_photo(databases: Databases, owner: Owner, entry_id: uuid.UUID) -> None:
    async with databases.owner.begin() as connection:
        await connection.execute(
            attachments.insert().values(
                attachment_id=uuid.uuid4(),
                request_id=uuid.uuid4(),
                entry_id=entry_id,
                owner_kind=owner.kind,
                owner_id=owner.owner_id,
                document_type="receipt",
                media_type="image/webp",
                size_bytes=1,
                created_at=datetime.now(UTC),
            )
        )


def _person() -> Owner:
    return Owner(kind=OwnerKind.USER, owner_id=uuid.uuid4())


async def _names_seen(session: ClientSession, owner: Owner, arguments: dict[str, Any]) -> set[str]:
    result = await session.call_tool(
        "find_my_entries", arguments, meta={META_KEY: mint(SECRET, owner)}
    )
    if result.is_error or result.structured_content is None:
        return set()
    return {row["transaction_name"] for row in result.structured_content["entries"]}


async def test_another_owner_named_in_the_arguments_is_ignored(databases: Databases) -> None:
    me, other = _person(), _person()
    await _add_entry(databases, me, "mine")
    await _add_entry(databases, other, "theirs")
    smuggled = {"owner_id": str(other.owner_id), "user_id": str(other.owner_id)}
    async with mcp_session(databases, SECRET) as session:
        assert await _names_seen(session, me, smuggled) == {"mine"}


async def test_a_token_signed_with_another_key_is_refused(databases: Databases) -> None:
    other = _person()
    await _add_entry(databases, other, "theirs")
    forged = mint(b"x" * 32, other)
    async with mcp_session(databases, SECRET) as session:
        result = await session.call_tool("find_my_entries", {}, meta={META_KEY: forged})
    assert result.is_error


async def test_garbled_tokens_are_refused_and_the_server_keeps_working(
    databases: Databases,
) -> None:
    me = _person()
    await _add_entry(databases, me, "mine")
    valid = mint(SECRET, me)
    _, payload, signature = valid.split(".")
    garbled: list[object] = [
        "",
        "v1..",
        "v1.x.é",
        f"v2.{payload}.{signature}",
        {"owner": "x"},
        [valid],
    ]
    async with mcp_session(databases, SECRET) as session:
        for token in garbled:
            result = await session.call_tool("find_my_entries", {}, meta={META_KEY: token})
            assert result.is_error, f"accepted {token!r}"
        assert await _names_seen(session, me, {}) == {"mine"}


async def test_an_expired_token_is_refused_at_the_tool(databases: Databases) -> None:
    me = _person()
    await _add_entry(databases, me, "mine")
    stale = mint(SECRET, me, now=datetime.now(UTC) - TOKEN_LIFETIME - timedelta(seconds=1))
    async with mcp_session(databases, SECRET) as session:
        result = await session.call_tool("find_my_entries", {}, meta={META_KEY: stale})
    assert result.is_error


async def test_a_personal_token_and_a_business_token_each_see_only_their_own_ledger(
    databases: Databases,
) -> None:
    person = _person()
    business = Owner(kind=OwnerKind.BUSINESS, owner_id=uuid.uuid4())
    await _add_entry(databases, person, "personal")
    await _add_entry(databases, business, "business")
    async with mcp_session(databases, SECRET) as session:
        assert await _names_seen(session, person, {}) == {"personal"}
        assert await _names_seen(session, business, {}) == {"business"}


async def test_a_search_pattern_matches_only_the_owners_own_names(databases: Databases) -> None:
    me, other = _person(), _person()
    await _add_entry(databases, me, "mine")
    await _add_entry(databases, other, "theirs")
    # A literal "%" or "_" matches no name here; an injection matches nothing either.
    async with mcp_session(databases, SECRET) as session:
        for pattern in ("%", "_", "' OR '1'='1", "theirs"):
            assert await _names_seen(session, me, {"name_contains": pattern}) == set()
        assert await _names_seen(session, me, {"name_contains": "min"}) == {"mine"}


async def test_photos_of_another_owners_entry_are_never_listed(databases: Databases) -> None:
    me, other = _person(), _person()
    my_entry = await _add_entry(databases, me, "mine")
    their_entry = await _add_entry(databases, other, "theirs")
    await _add_photo(databases, me, my_entry)
    await _add_photo(databases, other, their_entry)
    asked = {"entry_ids": [str(my_entry), str(their_entry)]}
    async with mcp_session(databases, SECRET) as session:
        result = await session.call_tool("list_photos", asked, meta={META_KEY: mint(SECRET, me)})
    assert result.structured_content is not None
    listed = [photo["entry_id"] for photo in result.structured_content["result"]]
    assert listed == [str(my_entry)]


async def test_only_the_four_owner_locked_tools_are_offered(databases: Databases) -> None:
    async with mcp_session(databases, SECRET) as session:
        listed = {tool.name for tool in (await session.list_tools()).tools}
        unknown = await session.call_tool("run_sql", {"sql": "SELECT 1"})
    assert listed == TOOLS
    assert unknown.is_error
