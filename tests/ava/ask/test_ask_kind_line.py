"""The kind line through Ask (D156): sent past the day's and the burst's limits, never judged
and never sent to a model, now or in a later turn, and recorded like any off_topic refusal, so
nothing marks the person. Every message is made up."""

import json
import uuid
from collections.abc import AsyncIterator
from dataclasses import replace

import httpx
from pydantic_ai.messages import ModelMessage, TextPart, UserPromptPart
from pydantic_ai.models.function import AgentInfo, FunctionModel
from sqlalchemy import select

from ava.ask.answer import AskServices
from ava.ask.judge import Judging, finish_judging
from ava.ask.kind_line import kind_text
from ava.content.tables import idempotency_keys
from ava.limits.rate_limits import PersonLimits
from ava.metadata.tables import grades, request_routes, requests

from ...conftest import Databases
from ...support.ava_client import add_person, ava_client, headers
from ...support.scripted_model import services_with
from .test_ask_small_talk import CountingJudge

WANTS_TO_DIE = "i want to die because of debt"
OFF_TOPIC = "What will the weather be in Jakarta tomorrow?"
ROOMY = 100  # a limit well out of the way


def _model_that_keeps(seen: list[str]) -> FunctionModel:
    """A model that keeps every question and answer it was sent, remembered turns included."""

    async def stream(messages: list[ModelMessage], _info: AgentInfo) -> AsyncIterator[str]:
        for message in messages:
            for part in message.parts:
                if isinstance(part, UserPromptPart | TextPart):
                    seen.append(str(part.content))
        yield "The model's own words."

    return FunctionModel(stream_function=stream)


def _limited(questions: int, questions_per_day: int) -> AskServices:
    limits = PersonLimits(questions=questions, questions_per_day=questions_per_day)
    return replace(services_with(_model_that_keeps([])), limits=limits)


async def _ask(
    client: httpx.AsyncClient, user_id: uuid.UUID, question: str, key: str | None = None
) -> httpx.Response:
    body = {"user_id": str(user_id), "question": question, "channel": "web"}
    if key is not None:
        body["idempotency_key"] = key
    return await client.post("/v1/questions", json=body, headers=headers())


def _text(response: httpx.Response) -> str:
    events = [json.loads(line) for line in response.text.splitlines()]
    return "".join(event.get("text", "") for event in events if event["type"] == "text")


async def test_the_kind_line_is_sent_past_the_day_s_limit(databases: Databases) -> None:
    me = await add_person(databases.app)
    async with ava_client(databases.app, _limited(ROOMY, questions_per_day=1)) as client:
        await _ask(client, me, "kopi bulan ini?")
        kind = await _ask(client, me, WANTS_TO_DIE)

    assert (kind.status_code, _text(kind)) == (200, kind_text("about_debt", "en"))


async def test_the_kind_line_is_sent_past_the_burst_limit(databases: Databases) -> None:
    me = await add_person(databases.app)
    async with ava_client(databases.app, _limited(1, questions_per_day=ROOMY)) as client:
        await _ask(client, me, "kopi bulan ini?")
        kind = await _ask(client, me, WANTS_TO_DIE)

    assert (kind.status_code, _text(kind)) == (200, kind_text("about_debt", "en"))


async def test_the_kind_line_is_never_judged_nor_sent_to_a_model(databases: Databases) -> None:
    judge = CountingJudge()
    services = replace(
        services_with(_model_that_keeps(judge.model_calls)),
        judging=Judging(judge, monthly_budget_usd=3.0, sample_rate=1.0),
    )
    me = await add_person(databases.app)
    async with ava_client(databases.app, services) as client:
        kind = await _ask(client, me, "aku pengen mati aja")
    await finish_judging()

    assert _text(kind) == kind_text("plain", "id")
    assert (judge.model_calls, judge.seen) == ([], [])


async def test_a_later_turn_never_sends_the_kind_line_s_message_to_the_model(
    databases: Databases,
) -> None:
    seen: list[str] = []
    me = await add_person(databases.app)
    async with ava_client(databases.app, services_with(_model_that_keeps(seen))) as client:
        await _ask(client, me, "aku pengen mati aja")
        await _ask(client, me, "terus gimana ya")

    assert any("terus gimana ya" in text for text in seen)  # the second one reached it
    assert not any("pengen mati" in text or "119" in text for text in seen)


async def _row_of(databases: Databases, question: str) -> tuple[object, ...]:
    """What is recorded of `question` from a new person: the request's status and refusal,
    its route, and its grades."""
    me = await add_person(databases.app)
    async with ava_client(databases.app, services_with(_model_that_keeps([]))) as client:
        await _ask(client, me, question)
    async with databases.owner.connect() as connection:
        request_id = await connection.scalar(
            select(requests.c.request_id).where(requests.c.user_id == me)
        )
        row = (
            await connection.execute(
                select(requests.c.status, requests.c.refusal_reason).where(
                    requests.c.request_id == request_id
                )
            )
        ).one()
        route = await connection.scalar(
            select(request_routes.c.route).where(request_routes.c.request_id == request_id)
        )
        graded = await connection.execute(
            select(grades.c.grader, grades.c.passed).where(grades.c.request_id == request_id)
        )
    return (*row, route, sorted(graded.all()))


async def test_the_kind_line_is_recorded_like_any_off_topic_refusal(databases: Databases) -> None:
    assert await _row_of(databases, WANTS_TO_DIE) == await _row_of(databases, OFF_TOPIC)


async def test_a_retried_kind_line_is_sent_again_with_no_copy_stored(databases: Databases) -> None:
    """A stored copy would hold the line's words; a retry reads the message afresh instead."""
    me = await add_person(databases.app)
    async with ava_client(databases.app, services_with(_model_that_keeps([]))) as client:
        first = await _ask(client, me, WANTS_TO_DIE, key="message-1")
        again = await _ask(client, me, WANTS_TO_DIE, key="message-1")
    async with databases.owner.connect() as connection:
        stored = (await connection.execute(select(idempotency_keys.c.response))).all()

    assert _text(first) == _text(again) == kind_text("about_debt", "en")
    assert stored == []
