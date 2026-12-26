"""A model call that fails (Yosan 1.0's failed questions, 2026-12-26).

The provider's HTTP status and short error code go on the generate span and in the log,
never its message, which can quote the question. And a failed turn leaves nothing in the
Ask thread: the next question is sent only the turns that were answered, so a tool call
left without its result can't make the next call fail.
"""

import json
import logging
import uuid
from collections.abc import AsyncIterator
from datetime import UTC, datetime

import httpx
import httpx2
import pytest
from openai import AsyncOpenAI
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
from pydantic_ai.exceptions import ModelHTTPError
from pydantic_ai.messages import (
    ModelMessage,
    RetryPromptPart,
    ToolCallPart,
    ToolReturnPart,
    UserPromptPart,
)
from pydantic_ai.models.function import AgentInfo, DeltaToolCall, DeltaToolCalls, FunctionModel
from pydantic_ai.models.openai import OpenAIChatModel
from pydantic_ai.providers.openai import OpenAIProvider

from ava.request.provider_failure import provider_failure

from ...conftest import Databases
from ...support.ava_client import add_person, ava_client, headers
from ...support.scripted_model import services_with, tool_results
from .test_chat_memory import earlier_turns

QUESTION = "berapa jajan di Toko Rahasia Kenanga bulan ini?"
PRIVATE_NAME = "Rahasia Kenanga"
MODEL_NAME = "gpt-5.4-mini"
MARCH = {"date_from": "2026-03-01", "date_to": "2026-03-31"}
Seen = list[list[ModelMessage]]


def _provider_answering(status: int, error: dict[str, object]) -> OpenAIChatModel:
    """The real OpenAI client and model, against a provider that answers `status`."""

    # httpx2: the openai client's own HTTP library, as its types name it.
    def handler(_request: httpx2.Request) -> httpx2.Response:
        return httpx2.Response(status, json={"error": error})

    http_client = httpx2.AsyncClient(transport=httpx2.MockTransport(handler))
    client = AsyncOpenAI(
        base_url="http://provider.test/v1", api_key="test", max_retries=0, http_client=http_client
    )
    return OpenAIChatModel(MODEL_NAME, provider=OpenAIProvider(openai_client=client))


async def _ask(client: httpx.AsyncClient, user_id: uuid.UUID, question: str) -> None:
    body = {"user_id": str(user_id), "question": question, "channel": "whatsapp"}
    response = await client.post("/v1/questions", json=body, headers=headers())
    assert response.status_code == 200


@pytest.mark.parametrize(
    ("status", "code", "kept_code"),
    [
        (402, "insufficient_quota", "insufficient_quota"),
        (429, "rate_limit_exceeded", "rate_limit_exceeded"),
        (500, f"internal error while reading: {QUESTION}", None),  # free text is never kept
    ],
)
async def test_a_failed_model_call_logs_and_traces_the_providers_status_not_its_message(
    databases: Databases,
    spans: InMemorySpanExporter,
    caplog: pytest.LogCaptureFixture,
    status: int,
    code: str,
    kept_code: str | None,
) -> None:
    user_id = await add_person(databases.app)
    error: dict[str, object] = {"message": f"echoing {QUESTION}", "type": code, "code": code}
    services = services_with(_provider_answering(status, error))
    with caplog.at_level(logging.WARNING):
        async with ava_client(databases.app, services) as client:
            await _ask(client, user_id, QUESTION)
    generate = next(span for span in spans.get_finished_spans() if span.name == "ava generate")
    attributes = dict(generate.attributes or {})
    assert attributes["error.type"] == "model_error"
    assert attributes["http.response.status_code"] == status
    assert attributes.get("ava.provider.error_code") == kept_code
    failed = [record.getMessage() for record in caplog.records if "model_call_failed" in record.msg]
    assert failed == [
        f"model_call_failed error_type=model_error status={status} provider_code={kept_code}"
    ]
    everything = " ".join(record.getMessage() for record in caplog.records) + str(attributes)
    assert PRIVATE_NAME not in everything


def test_a_failure_with_no_provider_answer_has_no_status() -> None:
    assert provider_failure(TimeoutError()) is None


def test_a_body_that_is_not_an_object_keeps_the_status_only() -> None:
    failure = provider_failure(ModelHTTPError(503, MODEL_NAME, body="upstream down"))
    assert failure is not None and (failure.status_code, failure.error_code) == (503, None)


def _failing_after_its_tool_call(seen: Seen) -> FunctionModel:
    """Answers "kopi" questions; for "internet" it calls a tool, then the provider fails,
    as Yosan 1.0's first failed question did (call 1 asked for a tool, call 2 failed)."""

    async def stream(
        messages: list[ModelMessage], _info: AgentInfo
    ) -> AsyncIterator[str | DeltaToolCalls]:
        prompts = [
            part for message in messages for part in message.parts
            if isinstance(part, UserPromptPart)
        ]  # fmt: skip
        if "internet" not in str(prompts[-1].content):
            seen.append(list(messages))
            yield "Belum ada catatan."
            return
        if not tool_results(messages):
            yield {0: DeltaToolCall(name="find_my_entries", json_args=json.dumps(MARCH))}
            return
        raise ModelHTTPError(429, MODEL_NAME, body={"code": "rate_limit_exceeded"})

    return FunctionModel(stream_function=stream)


async def test_a_turn_that_failed_after_a_tool_call_leaves_the_next_question_well_formed(
    databases: Databases,
) -> None:
    user_id = await add_person(databases.app)
    seen: Seen = []
    async with ava_client(
        databases.app, services_with(_failing_after_its_tool_call(seen))
    ) as client:
        await _ask(client, user_id, "kopi bulan ini?")
        await _ask(client, user_id, "internet bulan maret?")  # fails on its second call
        await _ask(client, user_id, "dan kopi bulan lalu?")
    today = datetime.now(UTC).date()
    next_question = seen[-1]
    assert earlier_turns(next_question) == [f"[{today}] kopi bulan ini?", "Belum ada catatan."]
    leftovers = (ToolCallPart, ToolReturnPart, RetryPromptPart)
    parts = [part for message in next_question for part in message.parts]
    assert not any(isinstance(part, leftovers) for part in parts)
