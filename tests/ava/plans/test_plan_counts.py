"""What the plans count (src/ava/plans/usage.py, D129): nothing from before plans started
(bug 163), and a question the person left mid-answer, but not one Ava failed (bug 168).
Pribadi's day is 3 questions here, for speed."""

import asyncio
import uuid
from collections.abc import AsyncIterator
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta

import pytest
from pydantic_ai.messages import ModelMessage
from pydantic_ai.models.function import AgentInfo, FunctionModel

from ava.ask.answer import AskServices, Question, answer_stream, prepare
from ava.limits.rate_limits import PersonLimits
from ava.plans.admission import admit_receipt
from ava.plans.catalog import PLANS, PlanName
from ava.plans.plan_on import plan_on
from ava.request.gates import Admission, RefusedError

from ...conftest import Databases
from ...support.ava_client import CALLER_KEY
from ...support.plans import person_who_joined, stored_receipt
from ...support.scripted_model import failing_model, services_with

ROOMY_WINDOW = 100  # the 10-minute burst guard out of the way
STARTED = datetime.now(UTC).date() - timedelta(days=60)
QUESTIONS = [f"kenapa pengeluaranku naik di minggu ke-{week}?" for week in range(1, 6)]


@pytest.fixture
def three_a_day(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(
        PLANS, PlanName.PRIBADI, replace(PLANS[PlanName.PRIBADI], ai_questions_per_day=3)
    )


def _answers_then_lingers() -> FunctionModel:
    """The whole answer at once, then a pause before the stream ends: a caller that stops
    reading at the last word leaves before `done`."""

    async def stream(_messages: list[ModelMessage], _info: AgentInfo) -> AsyncIterator[str]:
        yield "Karena kopi."
        await asyncio.sleep(30)

    return FunctionModel(stream_function=stream)


def _services(model: FunctionModel) -> AskServices:
    limits = PersonLimits(questions=ROOMY_WINDOW)
    return replace(services_with(model), limits=limits, plans_start_on=STARTED)


async def _admitted(databases: Databases, user_id: uuid.UUID, services: AskServices) -> int:
    """How many of the questions got a model answer started, each left before `done`."""
    admitted = 0
    for asked in QUESTIONS:
        admission = Admission(CALLER_KEY, str(uuid.uuid4()), user_id, None)
        prepared = await prepare(databases.app, Question(admission, asked), services)
        if isinstance(prepared, dict):
            continue  # refused
        admitted += 1
        stream = answer_stream(databases.app, prepared, services, asked)
        async for _event in stream:
            break  # the first words, then the caller goes
        await stream.aclose()
    return admitted


@pytest.mark.usefixtures("three_a_day")
async def test_a_question_left_mid_answer_still_uses_one_of_the_days(
    databases: Databases,
) -> None:
    me = await person_who_joined(databases, datetime.now(UTC) - timedelta(minutes=5))
    assert await _admitted(databases, me, _services(_answers_then_lingers())) == 3


@pytest.mark.usefixtures("three_a_day")
async def test_a_question_whose_model_failed_uses_none_of_the_days(databases: Databases) -> None:
    me = await person_who_joined(databases, datetime.now(UTC) - timedelta(minutes=5))
    assert await _admitted(databases, me, _services(failing_model())) == len(QUESTIONS)


async def test_receipts_kept_before_plans_started_leave_the_launch_month_empty(
    databases: Databases,
) -> None:
    starts_on, now = date(2027, 3, 15), datetime(2027, 3, 16, 5, tzinfo=UTC)
    me = await person_who_joined(databases, datetime(2027, 1, 5, tzinfo=UTC))
    for _ in range(100):  # Pribadi's whole month, kept on the 10th, before the start
        await stored_receipt(databases, me, datetime(2027, 3, 10, 5, tzinfo=UTC))
    async with databases.app.begin() as connection:
        today = await plan_on(connection, me, now, starts_on)
        assert today is not None
        try:
            await admit_receipt(connection, me, today, starts_on)
        except RefusedError as refusal:
            raise AssertionError(f"refused as {refusal.reason}") from None
