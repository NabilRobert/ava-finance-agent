"""Turning plans off and on again on the server (docs/deploy.md, "Plans"): emptying
AVA_PLANS_START_ON switches every limit off, and putting the same day back leaves the free
month, the paid days and what was counted before exactly as they were (bug 173's rule).
Receipts sent while it was empty would count once it is back (bug 175, accepted)."""

import uuid
from dataclasses import dataclass
from datetime import UTC, date, datetime

from ava.plans.admission import plan_that_applies, question_counts
from ava.plans.allowance import QuestionCounts
from ava.plans.plan_on import PlanToday
from ava.plans.usage import month_start, receipts_used

from ...conftest import Databases
from ...support.plans import add_paid_period, asked_a_model, person_who_joined, stored_receipt

STARTS_ON = date(2027, 2, 1)
IN_FREE_MONTH = datetime(2027, 2, 20, 5, tzinfo=UTC)
WHILE_PAID = datetime(2027, 3, 10, 5, tzinfo=UTC)  # 12:00 WIB, 10 March


@dataclass(frozen=True)
class Standing:
    plan: PlanToday | None
    questions: QuestionCounts | None
    receipts: int | None


async def _standing(
    databases: Databases, user_id: uuid.UUID, now: datetime, starts_on: date | None
) -> Standing:
    async with databases.app.begin() as connection:
        plan = await plan_that_applies(connection, user_id, None, now, starts_on)
        if plan is None:
            return Standing(None, None, None)
        assert starts_on is not None, f"on {plan.plan} while plans are off"
        questions = await question_counts(connection, user_id, plan, starts_on)
        receipts = await receipts_used(connection, user_id, month_start(plan), starts_on)
        return Standing(plan, questions, receipts)


async def test_emptying_the_start_day_and_putting_it_back_changes_nothing(
    databases: Databases,
) -> None:
    me = await person_who_joined(databases, datetime(2027, 1, 5, tzinfo=UTC))
    await add_paid_period(databases, me, date(2027, 3, 1), date(2027, 3, 31))
    for hour in (1, 2, 3):
        await asked_a_model(databases, me, datetime(2027, 3, 10, hour, tzinfo=UTC))
    await stored_receipt(databases, me, datetime(2027, 3, 9, 5, tzinfo=UTC))
    for now in (IN_FREE_MONTH, WHILE_PAID):
        before = await _standing(databases, me, now, STARTS_ON)
        assert await _standing(databases, me, now, None) == Standing(None, None, None)
        assert await _standing(databases, me, now, STARTS_ON) == before
    paid = await _standing(databases, me, WHILE_PAID, STARTS_ON)
    assert paid.plan is not None and paid.plan.reason == "paid"
    assert paid.questions == QuestionCounts(in_window=3, today=3) and paid.receipts == 1
    free = await _standing(databases, me, IN_FREE_MONTH, STARTS_ON)
    assert free.plan is not None and free.plan.reason == "free_month"
