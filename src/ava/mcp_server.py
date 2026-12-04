"""Ava's tools over MCP (D11), for clients other than Ava's own loop, behind mcp-gateway.

The same owner-locked functions as the in-process tools (src/ava/ask_tools.py),
but the owner comes from a signed token in each call's `_meta`
(src/ava/delegation.py), never from a tool argument the model could fill in.
"""

import uuid
from datetime import date
from typing import Any

from mcp.server.mcpserver import Context, MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from sqlalchemy.ext.asyncio import AsyncEngine

from ava.delegation import META_KEY, TokenError, verify
from ava.entries import EntryQuery, find_entries, photos_for
from ava.help_index import Embedder, search_help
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

    @server.tool()
    async def find_my_entries(
        ctx: Context,
        date_from: date | None = None,
        date_to: date | None = None,
        name_contains: str | None = None,
    ) -> dict[str, Any]:
        """The owner's entries between two dates, with the total per currency in minor units."""
        owner = _owner(ctx, secret)
        async with engine.connect() as connection:
            found = await find_entries(
                connection, owner, EntryQuery(date_from, date_to, name_contains)
            )
        return {
            "entries": [{**row, "entry_id": str(row["entry_id"])} for row in found.rows],
            "totals_by_currency_minor_units": found.totals_by_currency,
            "is_truncated": found.is_truncated,
        }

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
            photos = await photos_for(
                connection, owner, [uuid.UUID(entry_id) for entry_id in entry_ids]
            )
        return [
            {"attachment_id": str(p["attachment_id"]), "entry_id": str(p["entry_id"])}
            for p in photos
        ]

    return server
