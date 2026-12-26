"""A fake OpenAI-compatible model provider, for the real OpenAI client and model (D115).

It answers each call with the next of its scripted replies: an error status with an
OpenAI-shaped error body, or a short streamed answer. Nothing leaves the process: the
client's transport is httpx2's mock, the HTTP library the openai client is typed against.
"""

import json
from dataclasses import dataclass, field

import httpx2
from openai import AsyncOpenAI
from pydantic_ai.models.openai import OpenAIChatModel
from pydantic_ai.providers.openai import OpenAIProvider

MODEL_NAME = "gpt-5.4-mini"
ANSWER = "Belum ada catatan."


@dataclass(frozen=True)
class Failing:
    """An error reply: its status, and the error object's code, type and message. The type
    is the code unless given, as OpenAI sends them; LiteLLM sends a type and the status as
    the code."""

    status: int
    code: str | None = None
    message: str = "the provider refused"
    type: str | None = None


@dataclass(frozen=True)
class Answering:
    """A streamed answer, as the provider sends one."""

    text: str = ANSWER


type Reply = Failing | Answering


@dataclass
class FakeProvider:
    replies: list[Reply]
    calls: int = field(default=0, init=False)

    def model(self) -> OpenAIChatModel:
        http_client = httpx2.AsyncClient(transport=httpx2.MockTransport(self._handle))
        client = AsyncOpenAI(
            base_url="http://provider.test/v1",
            api_key="test",
            max_retries=0,
            http_client=http_client,
        )
        return OpenAIChatModel(MODEL_NAME, provider=OpenAIProvider(openai_client=client))

    def _handle(self, _request: httpx2.Request) -> httpx2.Response:
        reply = self.replies[min(self.calls, len(self.replies) - 1)]  # the last one repeats
        self.calls += 1
        if isinstance(reply, Failing):
            kind = reply.code if reply.type is None else reply.type
            error = {"message": reply.message, "type": kind, "code": reply.code}
            return httpx2.Response(reply.status, json={"error": error})
        return httpx2.Response(
            200, content=_streamed(reply.text), headers={"content-type": "text/event-stream"}
        )


def _streamed(text: str) -> bytes:
    """The answer as chat-completion chunks over server-sent events."""
    chunks: list[dict[str, object]] = [
        {"delta": {"role": "assistant", "content": text}, "finish_reason": None},
        {"delta": {}, "finish_reason": "stop"},
    ]
    lines = [
        "data: "
        + json.dumps(
            {
                "id": "chatcmpl-test",
                "object": "chat.completion.chunk",
                "created": 0,
                "model": MODEL_NAME,
                "choices": [{"index": 0, **chunk}],
            }
        )
        for chunk in chunks
    ]
    return ("\n\n".join([*lines, "data: [DONE]"]) + "\n\n").encode()
