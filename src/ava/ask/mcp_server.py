"""Ava's tools over MCP (D11), for clients other than Ava's own loop, behind mcp-gateway.

The same owner-locked functions as the in-process tools (src/ava/ask/tools.py),
but the owner comes from a signed token in each call's `_meta`
(src/ava/ask/delegation.py), never from a tool argument the model could fill in.
"""

import inspect
from datetime import date

from mcp.server.mcpserver import Context, MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from sqlalchemy.ext.asyncio import AsyncEngine

from ava.ask.delegation import LANGUAGE_META_KEY, META_KEY, TokenError, verify
from ava.ask.help_index import Embedder, search_help
from ava.ask.holdings import holdings_for_model
from ava.ask.tools import find_my_entries as find_my_entries_in_process
from ava.database.owner_scope import scope_to
from ava.entries.search import EntryQuery, entry_ids_from, find_entries, photos_for
from ava.metadata.records import Owner
from ava.metadata.vocabulary import OwnerKind


def _owner(ctx: Context, secret: bytes) -> Owner:
    meta = ctx.request_context.meta or {}
    try:
        return verify(secret, meta.get(META_KEY))
    except TokenError as error:
        raise ToolError(str(error)) from error


def build_mcp_server(engine: AsyncEngine, embedder: Embedder, secret: bytes) -> MCPServer:
    server = MCPServer("ava")

    # The in-process tool's description, which steers category questions: over the gateway the
    # model reads this one, so the two paths must not drift apart.
    @server.tool(description=inspect.getdoc(find_my_entries_in_process))
    # Each argument is a filter the model fills in: they are the tool schema it sees, so they
    # stay flat (one object argument would change the schema over MCP).
    async def find_my_entries(  # noqa: PLR0913
        ctx: Context,
        date_from: date | None = None,
        date_to: date | None = None,
        name_contains: str | None = None,
        category: str | None = None,
        biggest_first: bool = False,
    ) -> dict[str, object]:
        owner = _owner(ctx, secret)
        async with engine.connect() as connection:
            await scope_to(connection, owner)
            found = await find_entries(
                connection,
                owner,
                EntryQuery(
                    date_from,
                    date_to,
                    name_contains,
                    category=category,
                    biggest_first=biggest_first,
                ),
            )
        return found.as_tool_result()

    @server.tool()
    async def holdings_worth(ctx: Context, day: date | None = None) -> dict[str, object]:
        """The owner's holdings and net worth on a day, worked out in their home currency."""
        owner = _owner(ctx, secret)
        async with engine.connect() as connection:
            await scope_to(connection, owner)
            language = str((ctx.request_context.meta or {}).get(LANGUAGE_META_KEY, "en"))
            # A plain JSON object, so the tool's output schema stays as clients know it.
            return {**await holdings_for_model(connection, owner, day, language)}

    @server.tool()
    async def search_my_help(ctx: Context, topic: str) -> list[str]:
        """Ava's help and money tips for the owner's context."""
        owner = _owner(ctx, secret)
        [vector] = await embedder.embed([topic])
        context = "business" if owner.kind == OwnerKind.BUSINESS else "personal"
        async with engine.connect() as connection:
            return [chunk.body for chunk in await search_help(connection, vector, context)]

    @server.tool()
    async def list_photos(ctx: Context, entry_ids: list[str]) -> list[dict[str, str]]:
        """Ids of the owner's files attached to these entries; never the files (A3)."""
        owner = _owner(ctx, secret)
        async with engine.connect() as connection:
            await scope_to(connection, owner)
            photos = await photos_for(connection, owner, entry_ids_from(entry_ids))
        return [
            {"attachment_id": str(photo["attachment_id"]), "entry_id": str(photo["entry_id"])}
            for photo in photos
        ]

    return server
