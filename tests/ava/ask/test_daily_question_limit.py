"""The daily question limit (D66, src/ava/limits/rate_limits.py): counted in Postgres from the
person's own local midnight, so a restart can't reset it; refused questions don't count."""

import json
import uuid
from dataclasses import replace
from datetime import UTC, datetime, timedelta

import httpx
from sqlalchemy import update

from ava.ask.answer import AskServices
from ava.content.tables import users
from ava.limits.rate_limits import PersonLimits, questions_asked_today
from ava.metadata.tables import requests
from bot.answers import _final_text, _Streamed  # pyright: ignore[reportPrivateUsage]
from bot.frozen import InChat
from bot.lines_en import EN

from ...conftest import Databases
from ...support.ava_client import add_person, ava_client, headers
from ...support.scripted_model import scripted_model, services_with

ROOMY_WINDOW = 100  # the 10-minute burst guard out of the way


def _two_a_day() -> AskServices:
    services = services_with(scripted_model(None, lambda _results: "Halo."))
    return replace(services, limits=PersonLimits(questions=ROOMY_WINDOW, questions_per_day=2))


async def _ask(
    client: httpx.AsyncClient, user_id: uuid.UUID, question: str = "Berapa kopi?"
) -> httpx.Response:
    body = {"user_id": str(user_id), "question": question}
    return await client.post("/v1/questions", json=body, headers=headers())


async def _record(databases: Databases, user_id: uuid.UUID, at: datetime, status: str) -> None:
    async with databases.owner.begin() as connection:
        await connection.execute(
            requests.insert().values(
                request_id=uuid.uuid4(), user_id=user_id, kind="ask", status=status,
                refusal_reason="rate_limited" if status == "refused" else None,
                started_at=at, schema_version=1, updated_at=at,
            )
        )  # fmt: skip


async def test_a_question_past_today_s_limit_is_refused_for_today(databases: Databases) -> None:
    me = await add_person(databases.app)
    async with ava_client(databases.app, _two_a_day()) as client:
        answered = [(await _ask(client, me)).status_code for _ in range(2)]
        third = await _ask(client, me)
    assert answered == [200, 200]
    assert (third.status_code, third.json()["reason"]) == (429, "daily_limit")


async def test_small_talk_uses_none_of_the_day_s_questions(databases: Databases) -> None:
    me = await add_person(databases.app)
    async with ava_client(databases.app, _two_a_day()) as client:
        for small_talk in ("halo", "makasih", "🙂"):
            await _ask(client, me, small_talk)
        questions = [(await _ask(client, me)).status_code for _ in range(2)]
    assert questions == [200, 200]


async def test_plain_questions_count_towards_the_day_s_questions(databases: Databases) -> None:
    """Code answers them with no model (D125), but they are questions all the same."""
    me = await add_person(databases.app)
    async with ava_client(databases.app, _two_a_day()) as client:
        plain = [(await _ask(client, me, "pengeluaran bulan ini")).status_code for _ in range(2)]
        third = await _ask(client, me, "pengeluaran bulan ini")
    assert plain == [200, 200]
    assert (third.status_code, third.json()["reason"]) == (429, "daily_limit")


async def test_small_talk_past_the_day_s_limit_is_still_answered(databases: Databases) -> None:
    me = await add_person(databases.app)
    async with ava_client(databases.app, _two_a_day()) as client:
        for _ in range(2):
            await _ask(client, me)
        greeted = await _ask(client, me, "halo")
    last_event = json.loads(greeted.text.splitlines()[-1])
    assert (greeted.status_code, last_event["type"]) == (200, "done")


async def test_a_restart_doesn_t_reset_the_day_s_count(databases: Databases) -> None:
    me = await add_person(databases.app)
    async with ava_client(databases.app, _two_a_day()) as client:
        for _ in range(2):
            await _ask(client, me)
    async with ava_client(databases.app, _two_a_day()) as restarted:  # fresh limits in memory
        after_restart = await _ask(restarted, me)
    assert after_restart.json()["reason"] == "daily_limit"


async def test_refused_and_yesterday_s_questions_don_t_count(databases: Databases) -> None:
    me = await add_person(databases.app)
    now = datetime.now(UTC)
    await _record(databases, me, now, "refused")
    await _record(databases, me, now - timedelta(days=1, hours=1), "succeeded")
    async with databases.owner.connect() as connection:
        assert await questions_asked_today(connection, me, now) == 0


async def test_the_day_starts_at_the_person_s_own_midnight(databases: Databases) -> None:
    me = await add_person(databases.app)
    async with databases.owner.begin() as connection:
        await connection.execute(
            update(users).where(users.c.user_id == me).values(time_zone="Asia/Tokyo")
        )
    asked_at = datetime(2027, 1, 9, 14, 30, tzinfo=UTC)  # 23:30 in Tokyo on Jan 9
    await _record(databases, me, asked_at, "succeeded")
    next_morning = datetime(2027, 1, 9, 15, 30, tzinfo=UTC)  # 00:30 in Tokyo on Jan 10
    async with databases.owner.connect() as connection:
        assert await questions_asked_today(connection, me, asked_at + timedelta(minutes=5)) == 1
        assert await questions_asked_today(connection, me, next_morning) == 0


def test_the_bot_says_questions_are_back_tomorrow() -> None:
    streamed = _Streamed.__new__(_Streamed)
    streamed.pieces = []
    refusal: dict[str, object] = {"type": "refused", "status": "refused", "reason": "daily_limit"}
    assert (
        _final_text(streamed, refusal, EN, InChat("en", "telegram")).as_kwargs()["text"]
        == EN.questions_tomorrow
    )
