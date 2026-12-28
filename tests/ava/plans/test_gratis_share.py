"""Everyone on Gratis together may spend half of today's model budget (src/ava/plans/
gratis_share.py, D129); Pribadi's spending is not part of that half. One person keeps a
quarter of today on Gratis, and may spend half on Pribadi."""

import uuid
from datetime import UTC, date, datetime

from ava.limits.budget import budget_today
from ava.metadata.vocabulary import RefusalReason
from ava.plans.gratis_share import (
    ShareCheck,
    ensure_gratis_share,
    ensure_shares,
    gratis_spent_today,
)
from ava.plans.plan_on import plan_on
from ava.request.gates import RefusedError

from ...conftest import Databases
from ...support.plans import add_paid_period, person_who_joined, spent_on_a_question

BUDGET_USD = 10.0
STARTS_ON = date(2027, 2, 1)
NOW = datetime(2027, 3, 10, 5, tzinfo=UTC)  # 12:00 WIB
EARLIER_TODAY = datetime(2027, 3, 10, 1, tzinfo=UTC)
JOINED_AFTER = datetime(2027, 2, 5, tzinfo=UTC)


async def _half_of_today(databases: Databases) -> int:
    async with databases.app.connect() as connection:
        return -(-(await budget_today(connection, BUDGET_USD, NOW)).slice // 2)  # rounded up


async def _refusal(databases: Databases) -> RefusalReason | None:
    try:
        async with databases.app.connect() as connection:
            await ensure_gratis_share(connection, BUDGET_USD, NOW, STARTS_ON)
    except RefusedError as refusal:
        return refusal.reason
    return None


async def test_gratis_is_refused_once_it_has_spent_half_of_today(databases: Databases) -> None:
    half = await _half_of_today(databases)
    first = await person_who_joined(databases, JOINED_AFTER)
    second = await person_who_joined(databases, JOINED_AFTER)
    await spent_on_a_question(databases, first, EARLIER_TODAY, half // 2)
    assert await _refusal(databases) is None
    await spent_on_a_question(databases, second, EARLIER_TODAY, half - half // 2)
    assert await _refusal(databases) == RefusalReason.DAILY_LIMIT


async def test_pribadi_spending_is_not_part_of_the_gratis_half(databases: Databases) -> None:
    paying = await person_who_joined(databases, JOINED_AFTER)
    await add_paid_period(databases, paying, date(2027, 3, 1), date(2027, 3, 31))
    await spent_on_a_question(databases, paying, EARLIER_TODAY, await _half_of_today(databases))
    assert await _refusal(databases) is None


async def test_the_free_month_is_not_part_of_the_gratis_half(databases: Databases) -> None:
    early = await person_who_joined(databases, datetime(2027, 1, 5, tzinfo=UTC))
    in_free_month = datetime(2027, 2, 10, 5, tzinfo=UTC)
    await spent_on_a_question(databases, early, in_free_month, 1_000)
    async with databases.app.connect() as connection:
        assert await gratis_spent_today(connection, in_free_month, STARTS_ON) == 0


async def test_yesterdays_gratis_spending_is_not_counted(databases: Databases) -> None:
    person = await person_who_joined(databases, JOINED_AFTER)
    yesterday = datetime(2027, 3, 9, 10, tzinfo=UTC)
    await spent_on_a_question(databases, person, yesterday, await _half_of_today(databases))
    assert await _refusal(databases) is None


async def _shares_refusal(databases: Databases, user_id: uuid.UUID) -> RefusalReason | None:
    try:
        async with databases.app.connect() as connection:
            plan = await plan_on(connection, user_id, NOW, STARTS_ON)
            check = ShareCheck(user_id, BUDGET_USD, NOW, STARTS_ON)
            await ensure_shares(connection, check, plan)
    except RefusedError as refusal:
        return refusal.reason
    return None


async def test_one_person_on_gratis_keeps_the_quarter_of_today(databases: Databases) -> None:
    person = await person_who_joined(databases, JOINED_AFTER)
    over_a_quarter = await _half_of_today(databases) * 3 // 5  # 30% of the slice
    await spent_on_a_question(databases, person, EARLIER_TODAY, over_a_quarter)
    assert await _shares_refusal(databases, person) == RefusalReason.DAILY_LIMIT


async def test_one_person_on_pribadi_may_spend_half_of_today(databases: Databases) -> None:
    paying = await person_who_joined(databases, JOINED_AFTER)
    await add_paid_period(databases, paying, date(2027, 3, 1), date(2027, 3, 31))
    over_a_quarter = await _half_of_today(databases) * 3 // 5
    await spent_on_a_question(databases, paying, EARLIER_TODAY, over_a_quarter)
    assert await _shares_refusal(databases, paying) is None
    await spent_on_a_question(databases, paying, EARLIER_TODAY, over_a_quarter)  # now 60%
    assert await _shares_refusal(databases, paying) == RefusalReason.DAILY_LIMIT


async def test_joining_on_the_start_day_in_ones_own_zone_is_gratis_spend(
    databases: Databases,
) -> None:
    """22:30 WIB on the eve is already the start day in Tokyo: no free month there (bug 166),
    so what they spend is part of the Gratis half."""
    eve_in_jakarta = datetime(2027, 1, 31, 15, 30, tzinfo=UTC)
    tokyo = await person_who_joined(databases, eve_in_jakarta, zone="Asia/Tokyo")
    in_free_month = datetime(2027, 2, 10, 5, tzinfo=UTC)
    await spent_on_a_question(databases, tokyo, in_free_month, 1_000)
    async with databases.app.connect() as connection:
        plan = await plan_on(connection, tokyo, in_free_month, STARTS_ON)
        assert plan is not None and plan.reason == "gratis"
        assert await gratis_spent_today(connection, in_free_month, STARTS_ON) == 1_000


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
