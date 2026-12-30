"""The plans at Ask's door (src/ava/ask/plan_gate.py, D129): only a question a model answers
counts. Past the day's number one is told the day they come back; plain answers, small talk and
cached answers never stop. Pribadi keeps the old 30 a day, counting model answers only; here it
is 3, for speed. Unset, or set to a day to come, Ask keeps the old rule for everyone."""

import json
import uuid
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

import httpx
import pytest
from sqlalchemy import func, select

from ava.ask.answer import AskServices
from ava.content.plan_tables import model_questions
from ava.limits.rate_limits import PersonLimits
from ava.plans.catalog import PLANS, PlanName

from ...conftest import Databases
from ...support.ava_client import ava_client, headers
from ...support.plans import JAKARTA, person_who_joined
from ...support.scripted_model import scripted_model, services_with

ROOMY_WINDOW = 100  # the 10-minute burst guard out of the way
STARTED = datetime.now(UTC).date() - timedelta(days=60)
# Each needs the model: no plain reading (D125), no fixed line, and a different cache key.
MODEL_QUESTIONS = [f"kenapa pengeluaranku naik di minggu ke-{week}?" for week in range(1, 6)]


def _services(starts_on: date | None, per_day: int = 30) -> AskServices:
    services = services_with(scripted_model(None, lambda _results: "Karena kopi."))
    limits = PersonLimits(questions=ROOMY_WINDOW, questions_per_day=per_day)
    return replace(services, limits=limits, plans_start_on=starts_on)


async def _ask(client: httpx.AsyncClient, user_id: uuid.UUID, question: str) -> httpx.Response:
    body = {"user_id": str(user_id), "question": question}
    return await client.post("/v1/questions", json=body, headers=headers())


def _last_event(response: httpx.Response) -> dict[str, object]:
    return json.loads(response.text.splitlines()[-1])


async def _counted(databases: Databases, user_id: uuid.UUID) -> int:
    async with databases.owner.connect() as connection:
        query = select(func.count()).where(model_questions.c.user_id == user_id)
        return int(await connection.scalar(query) or 0)


@pytest.fixture(autouse=True)
def _three_a_day(monkeypatch: pytest.MonkeyPatch) -> None:
    three_a_day = replace(PLANS[PlanName.PRIBADI], ai_questions_per_day=3)
    monkeypatch.setitem(PLANS, PlanName.PRIBADI, three_a_day)


async def _newcomer(databases: Databases) -> uuid.UUID:
    """In their free month (D160)."""
    return await person_who_joined(databases, datetime.now(UTC) - timedelta(minutes=5))


async def test_the_fourth_model_question_of_the_day_is_refused_until_tomorrow(
    databases: Databases,
) -> None:
    me = await _newcomer(databases)
    async with ava_client(databases.app, _services(STARTED)) as client:
        answered = [(await _ask(client, me, asked)).status_code for asked in MODEL_QUESTIONS[:3]]
        fourth = await _ask(client, me, MODEL_QUESTIONS[3])
    assert answered == [200, 200, 200]
    assert (fourth.status_code, fourth.json()["reason"]) == (429, "daily_limit")
    tomorrow = datetime.now(ZoneInfo(JAKARTA)).date() + timedelta(days=1)
    assert fourth.json()["back_on"] == tomorrow.isoformat()
    assert await _counted(databases, me) == 3


async def test_past_the_days_questions_plain_answers_and_small_talk_still_come(
    databases: Databases,
) -> None:
    me = await _newcomer(databases)
    async with ava_client(databases.app, _services(STARTED)) as client:
        for asked in MODEL_QUESTIONS[:3]:
            await _ask(client, me, asked)
        plain = await _ask(client, me, "pengeluaran bulan ini")
        greeted = await _ask(client, me, "halo")
    assert (plain.status_code, _last_event(plain)["type"]) == (200, "done")
    assert (greeted.status_code, _last_event(greeted)["type"]) == (200, "done")


async def test_plain_questions_use_none_of_the_days_questions(databases: Databases) -> None:
    me = await _newcomer(databases)
    async with ava_client(databases.app, _services(STARTED)) as client:
        for _ in range(4):
            await _ask(client, me, "pengeluaran bulan ini")
        answered = [(await _ask(client, me, asked)).status_code for asked in MODEL_QUESTIONS[:3]]
    assert answered == [200, 200, 200]


async def test_pribadi_keeps_a_daily_ceiling_on_model_answers_only(
    databases: Databases, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Joined before the start: the free month of Pribadi (D129). Two a day here, for speed;
    the catalogue's is 30."""
    two_a_day = replace(PLANS[PlanName.PRIBADI], ai_questions_per_day=2)
    monkeypatch.setitem(PLANS, PlanName.PRIBADI, two_a_day)
    me = await person_who_joined(databases, datetime.now(UTC) - timedelta(days=90))
    soon = datetime.now(UTC).date() - timedelta(days=2)
    async with ava_client(databases.app, _services(soon)) as client:
        for _ in range(3):
            await _ask(client, me, "pengeluaran bulan ini")  # free: no model
        answered = [(await _ask(client, me, asked)).status_code for asked in MODEL_QUESTIONS[:2]]
        third = await _ask(client, me, MODEL_QUESTIONS[2])
    assert answered == [200, 200]
    assert (third.status_code, third.json()["reason"]) == (429, "daily_limit")


async def test_with_plans_unset_every_question_meets_the_old_daily_rule(
    databases: Databases,
) -> None:
    me = await _newcomer(databases)
    async with ava_client(databases.app, _services(None, per_day=2)) as client:
        for _ in range(2):
            await _ask(client, me, "pengeluaran bulan ini")
        third = await _ask(client, me, MODEL_QUESTIONS[0])
    assert (third.status_code, third.json()["reason"]) == (429, "daily_limit")
    assert await _counted(databases, me) == 0


async def test_with_plans_starting_later_nothing_changes(databases: Databases) -> None:
    me = await _newcomer(databases)
    later = datetime.now(UTC).date() + timedelta(days=30)
    async with ava_client(databases.app, _services(later)) as client:
        answered = [(await _ask(client, me, asked)).status_code for asked in MODEL_QUESTIONS]
    assert answered == [200] * len(MODEL_QUESTIONS)
    assert await _counted(databases, me) == 0


async def test_a_cached_answer_uses_none_of_the_days_questions(databases: Databases) -> None:
    me = await _newcomer(databases)
    async with ava_client(databases.app, _services(STARTED)) as client:
        for _ in range(3):
            await _ask(client, me, MODEL_QUESTIONS[0])
    assert await _counted(databases, me) == 1
