"""How an answer fails: timeouts named as timeouts, no hidden retries, a caller leaving (N7)."""

import asyncio
import base64
import contextlib
import dataclasses
import gc
import uuid
from collections.abc import AsyncGenerator

import pytest
from pydantic_ai.exceptions import ModelAPIError
from pydantic_ai.models.openai import OpenAIChatModel
from sqlalchemy import select

from ava.ask.answer import Question, answer_stream, prepare
from ava.ask.load_shedding import LoadShedder
from ava.ask.models import MODEL_CLIENT_RETRIES, build_ask_services
from ava.ask.record import AnswerEvent
from ava.gates import Admission
from ava.metadata.tables import requests, steps
from ava.settings import AvaSettings
from tests.conftest import Databases
from tests.support.ava_client import CALLER_KEY, add_person
from tests.support.scripted_model import failing_model, services_with, slow_model
from tests.support.waiting import wait_until

QUESTION = "What did I pay for internet in March?"


async def generate_outcome(databases: Databases) -> tuple[str | None, str | None]:
    async with databases.owner.connect() as connection:
        status = await connection.scalar(select(requests.c.status))
        error = await connection.scalar(
            select(steps.c.error_type).where(steps.c.step_kind == "generate")
        )
    return status, error


def _wrapped_timeout() -> ModelAPIError:
    """What PydanticAI raises when the provider times out: the timeout is only the cause."""
    try:
        raise ModelAPIError("gpt-5.4-mini", "Request timed out.") from TimeoutError()
    except ModelAPIError as error:
        return error


async def test_a_wrapped_model_timeout_is_recorded_as_a_timeout(databases: Databases) -> None:
    user_id = await add_person(databases.app)
    services = services_with(failing_model(_wrapped_timeout()))
    admission = Admission(CALLER_KEY, str(uuid.uuid4()), user_id, None)
    prepared = await prepare(databases.app, Question(admission, QUESTION), services)
    assert not isinstance(prepared, dict)
    events = [event async for event in answer_stream(databases.app, prepared, services, QUESTION)]
    assert events[-1]["type"] == "error"
    assert await generate_outcome(databases) == ("failed", "timeout")


async def _prepared_slow_answer(databases: Databases) -> AsyncGenerator[AnswerEvent]:
    user_id = await add_person(databases.app)
    services = services_with(slow_model(pause_seconds=30))
    admission = Admission(CALLER_KEY, str(uuid.uuid4()), user_id, None)
    prepared = await prepare(databases.app, Question(admission, QUESTION), services)
    assert not isinstance(prepared, dict)
    return answer_stream(databases.app, prepared, services, QUESTION)


async def test_a_caller_leaving_while_the_model_works_closes_the_request_as_cancelled(
    databases: Databases,
) -> None:
    stream = await _prepared_slow_answer(databases)
    first_words = asyncio.Event()

    async def listen() -> None:
        async for _event in stream:
            first_words.set()

    listener = asyncio.create_task(listen())
    await first_words.wait()
    listener.cancel()  # what the server does when the caller disconnects
    with contextlib.suppress(asyncio.CancelledError):
        await listener
    assert await generate_outcome(databases) == ("failed", "cancelled")


async def test_a_stream_closed_between_words_is_not_left_running(databases: Databases) -> None:
    stream = await _prepared_slow_answer(databases)
    await anext(stream)
    await stream.aclose()
    async with databases.owner.connect() as connection:
        assert await connection.scalar(select(requests.c.status)) == "failed"


async def test_closing_between_words_ends_the_model_run_in_the_callers_task(
    databases: Databases, caplog: pytest.LogCaptureFixture
) -> None:
    """Bug 82: the run is stopped in the caller's task, so asyncio has no generator left to
    close in a task of its own, and the caller isn't cancelled by PydanticAI's scope."""
    stream = await _prepared_slow_answer(databases)
    await anext(stream)
    await stream.aclose()
    # Anything the close left suspended is collected now, and asyncio's clean-up gets a
    # turn: before the fix, that cancelled this task through PydanticAI's cancel scope.
    gc.collect()
    await asyncio.sleep(0.05)
    caller = asyncio.current_task()
    assert caller is not None and caller.cancelling() == 0
    assert "error occurred during closing of asynchronous generator" not in caplog.text
    assert await generate_outcome(databases) == ("failed", "cancelled")


async def test_a_stream_dropped_without_a_close_leaves_its_caller_running(
    databases: Databases,
) -> None:
    """Bug 83: a stream nobody closes is closed by asyncio's clean-up in a task of its own;
    stopping the run from there must not cancel the task that opened it."""
    stream = await _prepared_slow_answer(databases)
    await anext(stream)
    del stream
    gc.collect()
    await asyncio.sleep(0.3)
    caller = asyncio.current_task()
    assert caller is not None and caller.cancelling() == 0


def test_the_model_client_never_retries_on_its_own() -> None:
    settings = AvaSettings(
        _env_file=None,  # pyright: ignore[reportCallIssue]
        caller_key=CALLER_KEY,
        master_key=base64.b64encode(b"k" * 32).decode(),
        model_api_key="test-key",
    )
    services = build_ask_services(settings, CALLER_KEY)
    model = services.model
    assert isinstance(model, OpenAIChatModel)
    assert model.client.max_retries == MODEL_CLIENT_RETRIES == 0


def test_the_reasoning_effort_setting_reaches_the_model() -> None:
    settings = AvaSettings(
        _env_file=None,  # pyright: ignore[reportCallIssue]
        caller_key=CALLER_KEY,
        master_key=base64.b64encode(b"k" * 32).decode(),
        answer_reasoning_effort="low",
    )
    model = build_ask_services(settings, CALLER_KEY).model
    assert isinstance(model, OpenAIChatModel)
    assert (model.settings or {}).get("openai_reasoning_effort") == "low"


async def test_a_caller_leaving_while_waiting_for_a_model_slot_is_not_left_running(
    databases: Databases,
) -> None:
    user_id = await add_person(databases.app)
    services = dataclasses.replace(
        services_with(slow_model(pause_seconds=30)), shedder=LoadShedder(slots=1)
    )
    holder, waiter = [
        await prepare(
            databases.app,
            Question(Admission(CALLER_KEY, str(uuid.uuid4()), user_id, None), QUESTION),
            services,
        )
        for _ in range(2)
    ]
    assert not isinstance(holder, dict) and not isinstance(waiter, dict)
    first_words = asyncio.Event()

    async def hold_the_slot() -> None:
        async for _event in answer_stream(databases.app, holder, services, QUESTION):
            first_words.set()

    async def wait_for_the_slot() -> None:
        async for _event in answer_stream(databases.app, waiter, services, QUESTION):
            pass

    holding = asyncio.create_task(hold_the_slot())
    await first_words.wait()
    waiting = asyncio.create_task(wait_for_the_slot())
    await wait_until(lambda: services.shedder.waiting == 1, "the second question to wait")
    for task in (waiting, holding):  # what the server does when the callers disconnect
        task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await task
    async with databases.owner.connect() as connection:
        waiter_status = await connection.scalar(
            select(requests.c.status).where(
                requests.c.request_id == waiter.deps.recorder.request_id
            )
        )
    assert waiter_status == "failed"
