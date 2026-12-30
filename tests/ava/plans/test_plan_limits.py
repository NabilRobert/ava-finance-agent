"""The plan's limits (src/ava/plans/admission.py, D129): Pribadi has 30 AI questions a day
within 300 a month, counted only when a model answers, and a monthly number of receipts; the
free month (D160) has the same. A business made before plans started keeps its own limits.
The tests read the numbers from the catalogue."""

import asyncio
import uuid
from datetime import UTC, date, datetime, timedelta

import pytest
from sqlalchemy import delete
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.content.tables import businesses
from ava.metadata.tables import requests
from ava.metadata.vocabulary import RefusalReason
from ava.plans.admission import admit_ai_question, admit_receipt, plan_that_applies
from ava.plans.catalog import PLANS, PlanName
from ava.plans.plan_on import PlanToday
from ava.plans.usage import note_model_question
from ava.request.gates import RefusedError

from ...conftest import Databases
from ...support.plans import (
    add_paid_period,
    asked_a_model,
    business_made,
    person_who_joined,
    stored_receipt,
)

STARTS_ON = date(2027, 2, 1)
JOINED = datetime(2027, 3, 1, tzinfo=UTC)  # after the start: in their free month on 10 March
PER_DAY = PLANS[PlanName.PRIBADI].ai_questions_per_day
MONTH_RECEIPTS = PLANS[PlanName.PRIBADI].receipts_per_month
NOW = datetime(2027, 3, 10, 5, tzinfo=UTC)  # 12:00 WIB, 10 March
EARLIER_TODAY = datetime(2027, 3, 10, 1, tzinfo=UTC)  # 08:00 WIB
YESTERDAY_EVENING = datetime(2027, 3, 9, 16, 30, tzinfo=UTC)  # 23:30 WIB, 9 March


async def _today(
    databases: Databases, user_id: uuid.UUID, business_id: uuid.UUID | None = None
) -> PlanToday | None:
    async with databases.app.connect() as connection:
        return await plan_that_applies(connection, user_id, business_id, NOW, STARTS_ON)


async def _question_refusal(databases: Databases, user_id: uuid.UUID) -> RefusedError | None:
    today = await _today(databases, user_id)
    assert today is not None
    try:
        async with databases.app.begin() as connection:
            await admit_ai_question(connection, user_id, today, STARTS_ON)
    except RefusedError as refusal:
        return refusal
    return None


async def _receipt_refusal(databases: Databases, user_id: uuid.UUID) -> RefusedError | None:
    today = await _today(databases, user_id)
    assert today is not None
    try:
        async with databases.app.begin() as connection:
            await admit_receipt(connection, user_id, today, STARTS_ON)
    except RefusedError as refusal:
        return refusal
    return None


async def test_the_question_past_the_days_number_is_refused_until_tomorrow(
    databases: Databases,
) -> None:
    user_id = await person_who_joined(databases, JOINED)
    for _ in range(PER_DAY - 1):
        await asked_a_model(databases, user_id, EARLIER_TODAY)
    assert await _question_refusal(databases, user_id) is None
    await asked_a_model(databases, user_id, EARLIER_TODAY)
    refusal = await _question_refusal(databases, user_id)
    assert refusal is not None
    assert (refusal.reason, refusal.back_on) == (RefusalReason.DAILY_LIMIT, date(2027, 3, 11))


async def test_the_day_counts_from_the_persons_own_midnight(databases: Databases) -> None:
    user_id = await person_who_joined(databases, JOINED)
    for _ in range(PER_DAY):
        await asked_a_model(databases, user_id, YESTERDAY_EVENING)
    assert await _question_refusal(databases, user_id) is None


@pytest.mark.parametrize("status", ["failed", "refused"])
async def test_a_question_without_an_answer_does_not_count(
    databases: Databases, status: str
) -> None:
    user_id = await person_who_joined(databases, JOINED)
    for _ in range(PER_DAY):
        await asked_a_model(databases, user_id, EARLIER_TODAY, status)
    assert await _question_refusal(databases, user_id) is None


async def test_a_question_still_running_counts(databases: Databases) -> None:
    user_id = await person_who_joined(databases, JOINED)
    for _ in range(PER_DAY):
        await asked_a_model(databases, user_id, EARLIER_TODAY, "running")
    assert await _question_refusal(databases, user_id) is not None


async def test_pribadi_counts_300_over_the_calendar_month(databases: Databases) -> None:
    user_id = await person_who_joined(databases, JOINED)
    await add_paid_period(databases, user_id, date(2027, 3, 1), date(2027, 3, 31))
    for day in range(299):
        at = datetime(2027, 3, 1, 2, tzinfo=UTC) + timedelta(minutes=day * 40)
        await asked_a_model(databases, user_id, at)
    await asked_a_model(databases, user_id, datetime(2027, 2, 28, 10, tzinfo=UTC))  # February
    assert await _question_refusal(databases, user_id) is None
    await asked_a_model(databases, user_id, EARLIER_TODAY)
    refusal = await _question_refusal(databases, user_id)
    # Crossing 300 today gives no extra; 3 a day from tomorrow until the 1st (bug 164).
    assert refusal is not None and refusal.back_on == date(2027, 3, 11)


async def test_a_business_made_before_plans_started_has_no_plan_limit(
    databases: Databases,
) -> None:
    user_id = await person_who_joined(databases, JOINED)
    older = await business_made(databases, user_id, datetime(2027, 1, 20, tzinfo=UTC))
    assert await _today(databases, user_id, older) is None


async def test_questions_in_an_older_business_do_not_count_toward_the_plan(
    databases: Databases,
) -> None:
    user_id = await person_who_joined(databases, JOINED)
    older = await business_made(databases, user_id, datetime(2027, 1, 20, tzinfo=UTC))
    for _ in range(PER_DAY):
        await asked_a_model(databases, user_id, EARLIER_TODAY, business_id=older)
    assert await _question_refusal(databases, user_id) is None


async def test_a_business_made_since_shares_the_askers_own_plan(databases: Databases) -> None:
    user_id = await person_who_joined(databases, JOINED)
    newer = await business_made(databases, user_id, datetime(2027, 3, 1, tzinfo=UTC))
    for _ in range(PER_DAY):
        await asked_a_model(databases, user_id, EARLIER_TODAY, business_id=newer)
    assert await _today(databases, user_id, newer) is not None
    assert await _question_refusal(databases, user_id) is not None


async def test_deleting_a_business_gives_back_none_of_its_use(databases: Databases) -> None:
    user_id = await person_who_joined(databases, JOINED)
    newer = await business_made(databases, user_id, datetime(2027, 3, 1, tzinfo=UTC))
    for _ in range(PER_DAY):
        await asked_a_model(databases, user_id, EARLIER_TODAY, business_id=newer)
    for _ in range(MONTH_RECEIPTS):
        await stored_receipt(databases, user_id, EARLIER_TODAY, business_id=newer)
    async with databases.owner.begin() as connection:  # as the deletion job does
        await connection.execute(delete(businesses).where(businesses.c.business_id == newer))
    assert await _question_refusal(databases, user_id) is not None
    assert await _receipt_refusal(databases, user_id) is not None


async def test_the_receipt_past_the_months_number_is_refused_until_the_first(
    databases: Databases,
) -> None:
    user_id = await person_who_joined(databases, JOINED)
    for _ in range(MONTH_RECEIPTS - 1):
        await stored_receipt(databases, user_id, datetime(2027, 3, 2, tzinfo=UTC))
    await stored_receipt(databases, user_id, datetime(2027, 2, 27, tzinfo=UTC))  # February
    assert await _receipt_refusal(databases, user_id) is None
    await stored_receipt(databases, user_id, EARLIER_TODAY)
    refusal = await _receipt_refusal(databases, user_id)
    assert refusal is not None
    assert (refusal.reason, refusal.back_on) == (RefusalReason.RECEIPT_LIMIT, date(2027, 4, 1))


async def test_two_questions_at_once_cannot_both_take_the_last_one(databases: Databases) -> None:
    user_id = await person_who_joined(databases, JOINED)
    for _ in range(PER_DAY - 1):
        await asked_a_model(databases, user_id, EARLIER_TODAY)
    today = await _today(databases, user_id)
    assert today is not None

    async def ask() -> bool:
        # As Ask does: check, then write the question's row, in one transaction.
        try:
            async with databases.app.begin() as connection:
                await admit_ai_question(connection, user_id, today, STARTS_ON)
                await asyncio.sleep(0.05)  # widen the gap between counting and writing
                await asked_row(connection, user_id)
        except RefusedError:
            return False
        return True

    admitted = await asyncio.gather(ask(), ask())
    assert sorted(admitted) == [False, True]


async def asked_row(connection: AsyncConnection, user_id: uuid.UUID) -> None:
    """The question's first request row and its place in the model's line, as Ask writes
    them in the transaction that checked the limit."""
    request_id = uuid.uuid4()
    await connection.execute(
        requests.insert().values(
            request_id=request_id, user_id=user_id, kind="ask", status="running",
            started_at=NOW, schema_version=1, updated_at=NOW,
        )
    )  # fmt: skip
    await note_model_question(connection, request_id, user_id, None, NOW)
