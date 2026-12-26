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
import pytest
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

from ava.request.provider_failure import FailureKind, failure_kind, provider_failure

from ...conftest import Databases
from ...support.ava_client import add_person, ava_client, headers
from ...support.fake_provider import MODEL_NAME, Failing, FakeProvider
from ...support.scripted_model import services_with, tool_results
from .test_chat_memory import earlier_turns

QUESTION = "berapa jajan di Toko Rahasia Kenanga bulan ini?"
PRIVATE_NAME = "Rahasia Kenanga"
MARCH = {"date_from": "2026-03-01", "date_to": "2026-03-31"}
Seen = list[list[ModelMessage]]


async def _ask(client: httpx.AsyncClient, user_id: uuid.UUID, question: str) -> None:
    body = {"user_id": str(user_id), "question": question, "channel": "whatsapp"}
    response = await client.post("/v1/questions", json=body, headers=headers())
    assert response.status_code == 200


@pytest.mark.parametrize(
    ("status", "code", "kept_code", "calls"),
    [
        (402, "insufficient_quota", "insufficient_quota", 1),
        (429, "rate_limit_exceeded", "rate_limit_exceeded", 2),  # tried once more (D115)
        (500, f"internal error while reading: {QUESTION}", None, 2),  # free text never kept
    ],
)
async def test_a_failed_model_call_logs_and_traces_the_providers_status_not_its_message(
    databases: Databases,
    spans: InMemorySpanExporter,
    caplog: pytest.LogCaptureFixture,
    status: int,
    code: str,
    kept_code: str | None,
    calls: int,
) -> None:
    user_id = await add_person(databases.app)
    provider = FakeProvider([Failing(status, code, f"echoing {QUESTION}")])
    with caplog.at_level(logging.WARNING):
        async with ava_client(databases.app, services_with(provider.model())) as client:
            await _ask(client, user_id, QUESTION)
    generates = [span for span in spans.get_finished_spans() if span.name == "ava generate"]
    assert provider.calls == len(generates) == calls
    for generate in generates:
        attributes = dict(generate.attributes or {})
        assert attributes["error.type"] == "model_error"
        assert attributes["http.response.status_code"] == status
        assert attributes.get("ava.provider.error_code") == kept_code
        assert PRIVATE_NAME not in str(attributes)
    failed = [record.getMessage() for record in caplog.records if "model_call_failed" in record.msg]
    line = f"model_call_failed error_type=model_error status={status} provider_code={kept_code}"
    assert failed == [line] * calls
    assert PRIVATE_NAME not in " ".join(record.getMessage() for record in caplog.records)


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


@pytest.mark.parametrize(
    ("status", "body", "code", "kind"),
    [
        # LiteLLM's budget error, whole and as OpenAI's client passes it (the inner object).
        (
            400,
            {"error": {"type": "budget_exceeded", "code": "400"}},
            "budget_exceeded",
            "out_of_credit",
        ),
        (
            400,
            {"type": "budget_exceeded", "code": "400", "param": None},
            "budget_exceeded",
            "out_of_credit",
        ),
        (
            429,
            {"error": {"type": "insufficient_quota", "code": "insufficient_quota"}},
            "insufficient_quota",
            "out_of_credit",
        ),
        (429, {"type": "rate_limit_error", "code": "429"}, "rate_limit_error", "transient"),
        # A credit word in "type" wins over another word in "code".
        (
            429,
            {"error": {"code": "billing_error", "type": "insufficient_quota"}},
            "insufficient_quota",
            "out_of_credit",
        ),
        (400, {"code": "400"}, None, "other"),  # digits alone are no code
    ],
)
def test_a_status_in_the_code_field_never_hides_the_type(
    status: int, body: dict[str, object], code: str | None, kind: FailureKind
) -> None:
    """Review of D115: LiteLLM's {"type": "budget_exceeded", "code": "400"} kept "400"."""
    failure = provider_failure(ModelHTTPError(status, MODEL_NAME, body=body))
    assert failure is not None and failure.error_code == code
    assert failure_kind(failure) == kind
