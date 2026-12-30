"""The four lengths a person can sign up for (D132): what each costs, and the days it would
run, which must be the days an approval then gives."""

from datetime import UTC, date, datetime

import pytest

from ava.content.payment_tables import MAX_MONTHS
from ava.payments.activation import activate
from ava.payments.choices import Choice, choices_for
from ava.plans.catalog import SIGN_UP_MONTHS

from ...conftest import Databases
from ...support.ava_client import headers
from ...support.payments import (
    STARTS_ON,
    Payer,
    add_payer,
    approved,
    paying_ava,
    post_sign_up,
)

NOON = datetime(2027, 3, 10, 5, tzinfo=UTC)  # in Jakarta
NO_DAYS = [(None, None)] * 4


async def _choices(databases: Databases, payer: Payer, at: datetime) -> list[Choice]:
    async with databases.app.connect() as connection:
        return await choices_for(connection, payer.user_id, at, STARTS_ON)


async def _days(
    databases: Databases, payer: Payer, at: datetime
) -> list[tuple[date | None, date | None]]:
    return [(each.first_day, each.ends_on) for each in await _choices(databases, payer, at)]


async def _pays_a_month(databases: Databases, payer: Payer, at: datetime) -> None:
    await approved(databases, payer, at)
    async with databases.app.begin() as connection:
        await activate(connection, payer.user_id, None, at, STARTS_ON)


@pytest.mark.parametrize("months", [1, 3, 6, 12])
async def test_each_length_is_sold_at_its_months_times_the_price(
    databases: Databases, months: int
) -> None:
    payer = await add_payer(databases)
    async with paying_ava(databases) as client:
        offered = (await client.get(payer.path, headers=headers())).json()["choices"]
        opened = await post_sign_up(client, payer, months)
    assert [choice["months"] for choice in offered] == [1, 3, 6, 12]
    [choice] = [choice for choice in offered if choice["months"] == months]
    assert (choice["amount_minor"], choice["currency"]) == (40_000 * months, "IDR")
    assert (opened.status_code, opened.json()["amount_minor"]) == (201, choice["amount_minor"])


def test_the_database_has_room_for_every_length_sold() -> None:
    assert max(SIGN_UP_MONTHS) <= MAX_MONTHS


async def test_when_unpaid_the_days_wait_for_the_approval(databases: Databases) -> None:
    payer = await add_payer(databases)
    assert await _days(databases, payer, NOON) == NO_DAYS


async def test_in_the_grace_the_days_wait_for_the_approval(databases: Databases) -> None:
    payer = await add_payer(databases)
    await _pays_a_month(databases, payer, NOON)  # to 9 April
    last_day, in_the_grace = (
        datetime(2027, 4, 9, 5, tzinfo=UTC),
        datetime(2027, 4, 10, 5, tzinfo=UTC),
    )
    assert (await _days(databases, payer, last_day))[0] == (date(2027, 4, 10), date(2027, 5, 9))
    assert await _days(databases, payer, in_the_grace) == NO_DAYS


async def test_on_a_paid_plan_the_new_months_follow_it(databases: Databases) -> None:
    payer = await add_payer(databases)
    await _pays_a_month(databases, payer, NOON)  # to 9 April
    assert await _days(databases, payer, NOON) == [
        (date(2027, 4, 10), date(2027, 5, 9)),
        (date(2027, 4, 10), date(2027, 7, 9)),
        (date(2027, 4, 10), date(2027, 10, 9)),
        (date(2027, 4, 10), date(2028, 4, 9)),
    ]


async def test_after_one_renewal_the_new_months_follow_the_renewal(databases: Databases) -> None:
    payer = await add_payer(databases)
    for _ in range(2):
        await _pays_a_month(databases, payer, NOON)
    assert (await _days(databases, payer, NOON))[0] == (date(2027, 5, 10), date(2027, 6, 9))


async def test_in_the_free_month_the_new_months_follow_it(databases: Databases) -> None:
    payer = await add_payer(databases, joined=datetime(2026, 9, 1, tzinfo=UTC))
    in_october = datetime(2026, 10, 10, 5, tzinfo=UTC)
    days = await _days(databases, payer, in_october)
    assert days[:2] == [
        (date(2026, 11, 1), date(2026, 11, 30)),
        (date(2026, 11, 1), date(2027, 1, 31)),
    ]


async def test_months_from_the_31st_end_with_their_month(databases: Databases) -> None:
    payer = await add_payer(databases)
    new_years_eve = datetime(2026, 12, 31, 5, tzinfo=UTC)
    await _pays_a_month(databases, payer, new_years_eve)  # to 30 January
    assert await _days(databases, payer, new_years_eve) == [
        (date(2027, 1, 31), date(2027, 2, 28)),
        (date(2027, 1, 31), date(2027, 4, 30)),
        (date(2027, 1, 31), date(2027, 7, 31)),
        (date(2027, 1, 31), date(2028, 1, 31)),
    ]


@pytest.mark.parametrize("months", SIGN_UP_MONTHS)
async def test_an_approval_gives_the_days_the_choice_named(
    databases: Databases, months: int
) -> None:
    payer = await add_payer(databases)
    await _pays_a_month(databases, payer, NOON)
    [choice] = [each for each in await _choices(databases, payer, NOON) if each.months == months]
    renewal = await approved(databases, payer, NOON, months)
    assert (renewal.first_day, renewal.last_day) == (choice.first_day, choice.ends_on)
    assert renewal.amount_minor == choice.amount_minor
