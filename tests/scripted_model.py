"""A scripted stand-in for the answer model: calls a tool, then answers. $0, no network."""

import hashlib
import json
from collections.abc import AsyncIterator, Callable

from pydantic_ai.messages import ModelMessage, ModelRequest, ToolReturnPart
from pydantic_ai.models.function import AgentInfo, DeltaToolCall, DeltaToolCalls, FunctionModel

from ava.ask import AskServices
from tests.ava_client import CALLER_KEY

EMBEDDING_SIZE = 8


class FakeEmbedder:
    """Repeatable vectors from a hash: the same text always lands in the same place."""

    async def embed(self, texts: list[str]) -> list[list[float]]:
        return [
            [byte / 255 for byte in hashlib.sha256(text.encode()).digest()[:EMBEDDING_SIZE]]
            for text in texts
        ]


def _tool_results(messages: list[ModelMessage]) -> list[ToolReturnPart]:
    return [
        part
        for message in messages
        if isinstance(message, ModelRequest)
        for part in message.parts
        if isinstance(part, ToolReturnPart)
    ]


def scripted_model(
    tool_args: dict[str, object] | None, answer: Callable[[list[ToolReturnPart]], str]
) -> FunctionModel:
    """First turn: call find_my_entries with `tool_args` (or skip tools if None). Then answer."""

    async def stream(
        messages: list[ModelMessage], _info: AgentInfo
    ) -> AsyncIterator[str | DeltaToolCalls]:
        results = _tool_results(messages)
        if tool_args is not None and not results:
            yield {0: DeltaToolCall(name="find_my_entries", json_args=json.dumps(tool_args))}
            return
        yield answer(results)

    return FunctionModel(stream_function=stream)


def failing_model() -> FunctionModel:
    async def stream(_messages: list[ModelMessage], _info: AgentInfo) -> AsyncIterator[str]:
        raise RuntimeError("the provider returned an error")
        yield ""  # pragma: no cover -- makes this an async generator

    return FunctionModel(stream_function=stream)


def services_with(model: FunctionModel, spend_cap_usd: float = 3.0) -> AskServices:
    return AskServices(
        model=model,
        model_name="gpt-5-mini",
        embedder=FakeEmbedder(),
        embedding_model="text-embedding-3-small",
        caller_key=CALLER_KEY,
        spend_cap_usd=spend_cap_usd,
    )
