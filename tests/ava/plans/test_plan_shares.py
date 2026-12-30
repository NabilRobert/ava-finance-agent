"""One person on Pribadi may spend half of today's model budget (src/ava/plans/plan_shares.py,
D129). Since D160 there is no free plan, so a newcomer's free month is Pribadi's half too, and
no shared cap stands between them and their own share."""

import uuid
from datetime import UTC, date, datetime

from ava.limits.budget import budget_today
from ava.metadata.vocabulary import RefusalReason
from ava.plans.plan_on import plan_on
from ava.plans.plan_shares import ShareCheck, ensure_shares
from ava.request.gates import RefusedError

from ...conftest import Databases
from ...support.plans import add_paid_period, person_who_joined, spent_on_a_question

BUDGET_USD = 10.0
STARTS_ON = date(2027, 2, 1)
NOW = datetime(2027, 3, 10, 5, tzinfo=UTC)  # 12:00 WIB
EARLIER_TODAY = datetime(2027, 3, 10, 1, tzinfo=UTC)
JOINED_AFTER = datetime(2027, 2, 5, tzinfo=UTC)
JOINED_IN_MARCH = datetime(2027, 3, 5, tzinfo=UTC)  # their free month covers NOW


async def _half_of_today(databases: Databases) -> int:
    async with databases.app.connect() as connection:
        return -(-(await budget_today(connection, BUDGET_USD, NOW)).slice // 2)  # rounded up


async def _shares_refusal(databases: Databases, user_id: uuid.UUID) -> RefusalReason | None:
    try:
        async with databases.app.connect() as connection:
            plan = await plan_on(connection, user_id, NOW, STARTS_ON)
            check = ShareCheck(user_id, BUDGET_USD, NOW, STARTS_ON)
            await ensure_shares(connection, check, plan)
    except RefusedError as refusal:
        return refusal.reason
    return None


async def test_a_newcomer_in_the_free_month_may_spend_half_of_today(databases: Databases) -> None:
    newcomer = await person_who_joined(databases, JOINED_IN_MARCH)
    over_a_quarter = await _half_of_today(databases) * 3 // 5  # 30% of the slice
    await spent_on_a_question(databases, newcomer, EARLIER_TODAY, over_a_quarter)
    assert await _shares_refusal(databases, newcomer) is None
    await spent_on_a_question(databases, newcomer, EARLIER_TODAY, over_a_quarter)  # now 60%
    assert await _shares_refusal(databases, newcomer) == RefusalReason.DAILY_LIMIT


async def test_what_others_spend_today_leaves_ones_own_share(databases: Databases) -> None:
    """Before D160 people on the free plan shared one half; nothing like it is left."""
    for _ in range(3):
        other = await person_who_joined(databases, JOINED_IN_MARCH)
        await spent_on_a_question(databases, other, EARLIER_TODAY, await _half_of_today(databases))
    newcomer = await person_who_joined(databases, JOINED_IN_MARCH)
    assert await _shares_refusal(databases, newcomer) is None


async def test_one_person_on_pribadi_may_spend_half_of_today(databases: Databases) -> None:
    paying = await person_who_joined(databases, JOINED_AFTER)
    await add_paid_period(databases, paying, date(2027, 3, 1), date(2027, 3, 31))
    over_a_quarter = await _half_of_today(databases) * 3 // 5
    await spent_on_a_question(databases, paying, EARLIER_TODAY, over_a_quarter)
    assert await _shares_refusal(databases, paying) is None
    await spent_on_a_question(databases, paying, EARLIER_TODAY, over_a_quarter)  # now 60%
    assert await _shares_refusal(databases, paying) == RefusalReason.DAILY_LIMIT


HIGHEST_ANSWER_MICROUSD = 5_600  # the dearest answer measured: $0.0056 (D122's runs)


async def test_thirty_of_the_dearest_answers_fit_in_pribadi_s_half_of_a_normal_day(
    databases: Databases,
) -> None:
    """1 June: a 30-day month with nothing spent yet, so today's slice is $10 / 30. After 29
    answers at the dearest cost seen, the 30th is still let through (D130)."""
    first_of_june = datetime(2027, 6, 1, 5, tzinfo=UTC)
    paying = await person_who_joined(databases, JOINED_AFTER)
    await add_paid_period(databases, paying, date(2027, 6, 1), date(2027, 6, 30))
    for minute in range(29):
        at = datetime(2027, 6, 1, 1, minute, tzinfo=UTC)
        await spent_on_a_question(databases, paying, at, HIGHEST_ANSWER_MICROUSD)
    async with databases.app.connect() as connection:
        plan = await plan_on(connection, paying, first_of_june, STARTS_ON)
        assert plan is not None and plan.plan == "pribadi"
        check = ShareCheck(paying, BUDGET_USD, first_of_june, STARTS_ON)
        await ensure_shares(connection, check, plan)
