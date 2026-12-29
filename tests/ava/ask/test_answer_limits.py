"""An answer's model requests and input tokens are capped (ANSWER_LIMITS): a model that
calls a tool forever, or a conversation too big for one, is stopped at the limit and
recorded as a failed GENERATE step, rather than calling and paying until the 30 s deadline."""

import json
from collections.abc import AsyncGenerator, AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import replace

from pydantic_ai import RunContext
from pydantic_ai.messages import ModelMessage
from pydantic_ai.models import ModelRequestParameters, StreamedResponse
from pydantic_ai.models.function import AgentInfo, DeltaToolCall, DeltaToolCalls, FunctionModel
from pydantic_ai.models.wrapper import WrapperModel
from pydantic_ai.settings import ModelSettings
from pydantic_ai.usage import RequestUsage
from sqlalchemy import func, select

from ava.ask.agent import MAX_INPUT_TOKENS, MAX_MODEL_REQUESTS, MAX_TOOL_CALLS
from ava.ask.answer import AskServices
from ava.metadata.tables import requests, steps

from ...conftest import Databases
from ...support.ava_client import add_person, ava_client, headers
from ...support.scripted_model import scripted_model, services_with

MARCH = {"date_from": "2026-03-01", "date_to": "2026-03-31"}


def _calls_a_tool_forever(model_calls: list[int]) -> FunctionModel:
    async def stream(
        _messages: list[ModelMessage], _info: AgentInfo
    ) -> AsyncIterator[DeltaToolCalls]:
        model_calls.append(1)
        yield {0: DeltaToolCall(name="find_my_entries", json_args=json.dumps(MARCH))}

    return FunctionModel(stream_function=stream)


class _ReportsInputTokens(WrapperModel):
    """Reports `input_tokens` for each request, as a provider counts a big prompt: the test
    model's streams report about 50 whatever they are sent."""

    def __init__(self, wrapped: FunctionModel, input_tokens: int) -> None:
        super().__init__(wrapped)
        self.input_tokens = input_tokens

    @asynccontextmanager
    async def request_stream(
        self,
        messages: list[ModelMessage],
        model_settings: ModelSettings | None,
        model_request_parameters: ModelRequestParameters,
        run_context: RunContext[object] | None = None,
    ) -> AsyncGenerator[StreamedResponse]:
        async with self.wrapped.request_stream(
            messages, model_settings, model_request_parameters, run_context
        ) as response:
            # Added in place before the stream adds its own, so every later total keeps it.
            response.usage.incr(RequestUsage(input_tokens=self.input_tokens))
            yield response


async def _ask(databases: Databases, services: AskServices) -> list[dict[str, object]]:
    user_id = await add_person(databases.app)
    async with ava_client(databases.app, services) as client:
        question = {
            "user_id": str(user_id),
            "question": "What did I pay for internet before April?",
        }
        response = await client.post("/v1/questions", json=question, headers=headers())
    return [json.loads(line) for line in response.text.splitlines()]


async def test_a_model_calling_tools_forever_is_stopped_at_the_request_limit(
    databases: Databases,
) -> None:
    model_calls: list[int] = []

    events = await _ask(databases, services_with(_calls_a_tool_forever(model_calls)))

    assert len(model_calls) == MAX_MODEL_REQUESTS
    assert events[-1]["type"] == "error"


async def test_a_stopped_answer_is_recorded_as_a_failed_generate_step(
    databases: Databases,
) -> None:
    await _ask(databases, services_with(_calls_a_tool_forever([])))

    async with databases.owner.connect() as connection:
        status = await connection.scalar(select(requests.c.status))
        error = await connection.scalar(
            select(steps.c.error_type).where(steps.c.step_kind == "generate")
        )
        tool_steps = await connection.scalar(
            select(func.count()).select_from(steps).where(steps.c.step_kind == "find_entries")
        )
    assert (status, error) == ("failed", "model_error")
    assert tool_steps == MAX_TOOL_CALLS  # each request's call ran; the next request didn't


def _over_the_input_cap(model: FunctionModel) -> AskServices:
    """`model`, with each of its requests reported as over the cap on its own."""
    return replace(services_with(model), model=_ReportsInputTokens(model, MAX_INPUT_TOKENS + 1))


async def test_an_answer_over_the_input_token_cap_is_stopped_after_that_request(
    databases: Databases,
) -> None:
    model_calls: list[int] = []

    events = await _ask(databases, _over_the_input_cap(_calls_a_tool_forever(model_calls)))

    assert len(model_calls) == 1
    assert events[-1]["type"] == "error"


async def test_an_answer_over_the_input_token_cap_is_a_failed_step_that_counts_its_cost(
    databases: Databases,
) -> None:
    answers_at_once = scripted_model(None, lambda _results: "Kamu bayar Rp350.000.")

    await _ask(databases, _over_the_input_cap(answers_at_once))

    async with databases.owner.connect() as connection:
        status = await connection.scalar(select(requests.c.status))
        generate = (
            await connection.execute(
                select(steps.c.error_type, steps.c.input_tokens).where(
                    steps.c.step_kind == "generate"
                )
            )
        ).one()
    assert (status, generate.error_type) == ("failed", "model_error")
    assert generate.input_tokens > MAX_INPUT_TOKENS  # the request that showed it was paid for
