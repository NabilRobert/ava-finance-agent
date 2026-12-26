"""A scripted stand-in for the answer model: calls a tool, then answers. $0, no network."""

import asyncio
import hashlib
import json
from collections.abc import AsyncIterator, Callable
from typing import TypedDict

from pydantic import TypeAdapter
from pydantic_ai.messages import ModelMessage, ModelRequest, ToolReturnPart
from pydantic_ai.models import Model
from pydantic_ai.models.function import AgentInfo, DeltaToolCall, DeltaToolCalls, FunctionModel

from ava.ask.answer import AskServices

from .ava_client import CALLER_KEY

EMBEDDING_SIZE = 8


class FakeEmbedder:
    """Repeatable vectors from a hash: the same text always lands in the same place."""

    async def embed(self, texts: list[str]) -> list[list[float]]:
        return [
            [byte / 255 for byte in hashlib.sha256(text.encode()).digest()[:EMBEDDING_SIZE]]
            for text in texts
        ]


def tool_results(messages: list[ModelMessage]) -> list[ToolReturnPart]:
    return [
        part
        for message in messages
        if isinstance(message, ModelRequest)
        for part in message.parts
        if isinstance(part, ToolReturnPart)
    ]


class FoundEntriesJson(TypedDict):
    """What find_my_entries returns, as far as these tests read it: the entries found."""

    entries: list[dict[str, object]]


# pydantic-ai types a tool's result as any JSON-like value, so it is checked here once.
_FOUND_ENTRIES = TypeAdapter(FoundEntriesJson)


def found_entries(results: list[ToolReturnPart]) -> list[dict[str, object]]:
    """Every entry the find_my_entries calls returned, as the model saw them."""
    found: list[dict[str, object]] = []
    for result in results:
        found += _FOUND_ENTRIES.validate_python(result.content)["entries"]
    return found


def scripted_model(
    tool_args: dict[str, object] | None,
    answer: Callable[[list[ToolReturnPart]], str],
    tool: str = "find_my_entries",
) -> FunctionModel:
    """First turn: call `tool` with `tool_args` (or skip tools if None). Then answer."""

    async def stream(
        messages: list[ModelMessage], _info: AgentInfo
    ) -> AsyncIterator[str | DeltaToolCalls]:
        results = tool_results(messages)
        if tool_args is not None and not results:
            yield {0: DeltaToolCall(name=tool, json_args=json.dumps(tool_args))}
            return
        yield answer(results)

    return FunctionModel(stream_function=stream)


def failing_model(error: Exception | None = None) -> FunctionModel:
    """A model whose provider fails with `error` (a plain provider error by default)."""

    async def stream(_messages: list[ModelMessage], _info: AgentInfo) -> AsyncIterator[str]:
        raise error or RuntimeError("the provider returned an error")
        yield ""  # pragma: no cover -- makes this an async generator

    return FunctionModel(stream_function=stream)


def slow_model(pause_seconds: float) -> FunctionModel:
    """Says a first word, then pauses before the rest, so a caller can leave in between."""

    async def stream(_messages: list[ModelMessage], _info: AgentInfo) -> AsyncIterator[str]:
        yield "Looking "
        await asyncio.sleep(pause_seconds)
        yield "it up."

    return FunctionModel(stream_function=stream)


def services_with(model: Model, monthly_budget_usd: float = 10.0) -> AskServices:
    return AskServices(
        model=model,
        model_name="gpt-5.4-mini",
        embedder=FakeEmbedder(),
        embedding_model="text-embedding-3-small",
        caller_key=CALLER_KEY,
        monthly_budget_usd=monthly_budget_usd,
    )
