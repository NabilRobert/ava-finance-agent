"""Ava's own loop reaching its tools over MCP, through mcp-gateway (D11).

The gateway path, used when AVA_TOOLS_URL is set (the deployed compose file sets none,
so there the tools run in-process): Ava's model calls the same four tools, but they run in
Ava's MCP server (src/ava/ask/mcp_server.py) behind the gateway, which checks
Ava's gateway key, allows only these tools, audits each call and scans each
result for prompt injection. Around every call this module
- mints a fresh owner token into the call's `_meta` (the gateway forwards it
  unchanged; the server trusts nothing else for whose data to read);
- records the call as a step, exactly as the in-process tools do;
- keeps what was retrieved, for the grounding check and the photo list.

With no AVA_TOOLS_URL set, Ava uses the in-process tools instead
(src/ava/ask/tools.py): same behaviour, no network hop, used by the tests.
"""

import uuid
from collections.abc import Iterable
from typing import NotRequired, TypedDict, TypeGuard

import httpx
from pydantic import TypeAdapter
from pydantic_ai import RunContext
from pydantic_ai.mcp import CallToolFunc, MCPToolset, ProcessToolCallback, ToolResult

from ava.ask.delegation import LANGUAGE_META_KEY, META_KEY, mint
from ava.ask.holdings import HoldingsResult, note_holdings
from ava.ask.tools import AskDeps, note_found
from ava.entries.left_over import LeftOver
from ava.entries.search import CategoryTotals, DirectionTotals, EntrySearch, entry_ids_from
from ava.limits.pricing import estimate_tokens
from ava.metadata.vocabulary import ErrorType, StepKind
from ava.request.recording import ModelUsage, StepFailedError

# mcp-gateway's notice when it blocks an output as an injection (mcp-gateway
# src/mcp_gateway/proxy.py: BLOCK_NOTICE). It carries no reason code, so the
# phrase is matched; any other failed call is a plain tool error.
GATEWAY_INJECTION_NOTICE = "appears to contain instructions aimed at you"

STEP_OF_TOOL = {
    "find_my_entries": StepKind.FIND_ENTRIES,
    "holdings_worth": StepKind.FIND_HOLDINGS,
    "search_my_help": StepKind.SEARCH_HELP,
    "list_photos": StepKind.LIST_PHOTOS,
}


class _FoundEntries(TypedDict):
    """find_my_entries' result as it comes back over MCP (entries/search.py: as_tool_result)."""

    entries: list[dict[str, object]]
    totals_minor_units: NotRequired[DirectionTotals]
    category_totals_minor_units: NotRequired[CategoryTotals]
    entry_count: NotRequired[int]
    left_over: NotRequired[LeftOver]  # only for a search no name or category narrows (D122)


class _Photo(TypedDict):
    """One of list_photos' results."""

    attachment_id: str
    entry_id: str


# The tools' results come back over the network as plain JSON: each is checked against its
# shape as it arrives, before anything of it is kept.
FOUND_ENTRIES = TypeAdapter(_FoundEntries)
HOLDINGS = TypeAdapter[HoldingsResult](HoldingsResult)
PHOTOS = TypeAdapter(list[_Photo])


def _is_iterable(value: object) -> TypeGuard[Iterable[object]]:
    """Whether a value the model sent can be gone through, item by item."""
    return isinstance(value, Iterable)


def _only_retrieved(deps: AskDeps, arguments: dict[str, object]) -> dict[str, object]:
    """Photos only for entries this answer has already retrieved, as in-process."""
    sent = arguments.get("entry_ids", [])
    if not _is_iterable(sent):
        # As before: the call fails, as going through a number or null always made it fail.
        raise TypeError(f"list_photos' entry_ids must be a list, not {type(sent).__name__}")
    asked = entry_ids_from(sent)
    entry_ids = [str(entry_id) for entry_id in asked if entry_id in deps.retrieved_entry_ids]
    return {**arguments, "entry_ids": entry_ids}


def _keep_retrieved(deps: AskDeps, name: str, result: ToolResult) -> None:
    if name == "find_my_entries":
        found = FOUND_ENTRIES.validate_python(result)
        rows = found["entries"]
        if not rows:
            raise StepFailedError(ErrorType.EMPTY_RETRIEVAL)
        deps.retrieved_entry_ids.update(uuid.UUID(str(row["entry_id"])) for row in rows)
        searched = EntrySearch(
            rows=rows,
            totals=found.get("totals_minor_units", {}),
            category_totals=found.get("category_totals_minor_units", {}),
            entry_count=found.get("entry_count", len(rows)),
            left_over=found.get("left_over"),
        )
        note_found(deps, searched)
    elif name == "holdings_worth":
        note_holdings(deps.holdings, HOLDINGS.validate_python(result))
    elif name == "list_photos":
        deps.photo_ids.extend(photo["attachment_id"] for photo in PHOTOS.validate_python(result))


def _error_type(error: Exception) -> ErrorType:
    if GATEWAY_INJECTION_NOTICE in str(error):
        return ErrorType.INJECTION_BLOCKED
    return ErrorType.TOOL_ERROR


async def _call(
    call_tool: CallToolFunc, name: str, arguments: dict[str, object], token: str, language: str
) -> ToolResult:
    try:
        metadata = {META_KEY: token, LANGUAGE_META_KEY: language}
        return await call_tool(name, arguments, metadata=metadata)
    except Exception as error:
        raise StepFailedError(_error_type(error)) from error


def _owner_token_hook(secret: bytes) -> ProcessToolCallback:
    async def call_with_owner_token(
        ctx: RunContext[AskDeps], call_tool: CallToolFunc, name: str, arguments: dict[str, object]
    ) -> ToolResult:
        deps = ctx.deps
        if name == "list_photos":
            arguments = _only_retrieved(deps, arguments)
        result: ToolResult | None = None
        try:
            with deps.recorder.step(STEP_OF_TOOL[name]) as usage:
                if name == "search_my_help":
                    topic = str(arguments.get("topic", ""))
                    usage.append(ModelUsage(deps.embedding_model, estimate_tokens(topic), 0))
                token = mint(secret, deps.owner)
                result = await _call(call_tool, name, arguments, token, deps.language)
                _keep_retrieved(deps, name, result)
        except StepFailedError as failure:
            if failure.error_type != ErrorType.EMPTY_RETRIEVAL:
                raise
            # Recorded as a failed step, but answered: "nothing found" is a fair answer.
        assert result is not None  # set before the only failure that is answered
        return result

    return call_with_owner_token


def gateway_toolset(
    url: str, gateway_key: str | None, secret: bytes, http_client: httpx.AsyncClient | None = None
) -> MCPToolset:
    """Ava's tools at `url` (the gateway's Ava route), with Ava's own gateway key.

    Tests pass an `http_client` that reaches an in-process server.
    """
    headers = {"Authorization": f"Bearer {gateway_key}"} if gateway_key else None
    return MCPToolset(
        url,
        headers=headers,
        process_tool_call=_owner_token_hook(secret),
        tool_error_behavior="error",
        http_client=http_client,
    )
