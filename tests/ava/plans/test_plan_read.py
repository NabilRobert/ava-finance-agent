"""GET /v1/plan (src/ava/api/plan.py, D129): the person's plan and until when, what is used
and left with the day each comes back, and every plan's numbers for the Paket page. While
plans are off for them it answers 404."""

import uuid
from dataclasses import replace
from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

import httpx

from ava.plans.admission import next_month
from ava.plans.catalog import MONEY_BACK_WORKING_DAYS, PAYMENT_CHECK_WORKING_DAYS
from ava.plans.plan_on import last_day_of_month_from

from ...conftest import Databases
from ...support.ava_client import ava_client, headers
from ...support.plans import (
    JAKARTA,
    add_paid_period,
    asked_a_model,
    person_who_joined,
    stored_receipt,
)
from ...support.scripted_model import failing_model, services_with

TODAY = datetime.now(UTC).date()


async def _read(databases: Databases, user_id: uuid.UUID, starts_on: date | None) -> httpx.Response:
    services = replace(services_with(failing_model()), plans_start_on=starts_on)
    async with ava_client(databases.app, services) as client:
        return await client.get("/v1/plan", params={"user_id": str(user_id)}, headers=headers())


async def test_a_newcomer_reads_their_free_month_and_what_is_used_and_left(
    databases: Databases,
) -> None:
    """Joined after the start: a month of Pribadi from their own first day (D160)."""
    now = datetime.now(UTC)
    me = await person_who_joined(databases, now - timedelta(minutes=10))
    for _ in range(2):
        await asked_a_model(databases, me, now - timedelta(minutes=1))
    for _ in range(3):
        await stored_receipt(databases, me, now - timedelta(minutes=1))
    answer = (await _read(databases, me, TODAY - timedelta(days=30))).json()
    joined_on = (now - timedelta(minutes=10)).astimezone(ZoneInfo(JAKARTA)).date()
    jakarta_today = datetime.now(ZoneInfo(JAKARTA)).date()
    assert (answer["plan"], answer["reason"], answer["ends_on"]) == (
        "pribadi",
        "free_month",
        last_day_of_month_from(joined_on).isoformat(),
    )
    assert answer["questions"] == {
        "used": 2,
        "left": 298,
        "back_on": next_month(jakarta_today).isoformat(),
    }
    assert answer["receipts"] == {
        "used": 3,
        "left": 97,
        "back_on": next_month(jakarta_today).isoformat(),
    }


async def test_every_plan_s_numbers_come_from_the_catalogue(databases: Databases) -> None:
    me = await person_who_joined(databases, datetime.now(UTC) - timedelta(minutes=10))
    offers = (await _read(databases, me, TODAY - timedelta(days=30))).json()["plans"]
    pribadi = next(offer for offer in offers if offer["name"] == "pribadi")
    assert (pribadi["price_minor"], pribadi["currency"]) == (40_000, "IDR")
    assert pribadi["limits"] == {
        "ai_questions": 300,
        "question_window": "month",
        "ai_questions_per_day": 30,
        "ai_questions_a_day_after": 3,
        "receipts_per_month": 100,
    }


async def test_the_money_back_time_is_the_catalogs_for_the_paket_page(
    databases: Databases,
) -> None:
    me = await person_who_joined(databases, datetime.now(UTC) - timedelta(minutes=10))
    answer = (await _read(databases, me, TODAY - timedelta(days=30))).json()
    assert answer["money_back_working_days"] == MONEY_BACK_WORKING_DAYS


async def test_the_payment_check_time_is_the_catalogs_for_the_paket_page(
    databases: Databases,
) -> None:
    me = await person_who_joined(databases, datetime.now(UTC) - timedelta(minutes=10))
    answer = (await _read(databases, me, TODAY - timedelta(days=30))).json()
    fewest, most = PAYMENT_CHECK_WORKING_DAYS
    assert answer["payment_check_working_days"] == {"fewest": fewest, "most": most}


async def test_the_plan_says_the_zone_its_days_follow(databases: Databases) -> None:
    me = await person_who_joined(databases, datetime.now(UTC) - timedelta(minutes=10))
    answer = (await _read(databases, me, TODAY - timedelta(days=30))).json()
    assert answer["time_zone"] == "Asia/Jakarta"


async def test_someone_from_before_the_start_reads_their_free_month(databases: Databases) -> None:
    me = await person_who_joined(databases, datetime.now(UTC) - timedelta(days=90))
    started = TODAY - timedelta(days=3)
    answer = (await _read(databases, me, started)).json()
    assert (answer["plan"], answer["reason"]) == ("pribadi", "free_month")
    assert answer["ends_on"] == last_day_of_month_from(started).isoformat()


async def test_with_plans_unset_there_is_no_plan_to_read(databases: Databases) -> None:
    me = await person_who_joined(databases, datetime.now(UTC) - timedelta(minutes=10))
    assert (await _read(databases, me, None)).status_code == 404


async def test_with_plans_starting_later_there_is_no_plan_to_read(databases: Databases) -> None:
    me = await person_who_joined(databases, datetime.now(UTC) - timedelta(minutes=10))
    assert (await _read(databases, me, TODAY + timedelta(days=5))).status_code == 404


async def test_an_unknown_person_has_no_plan_to_read(databases: Databases) -> None:
    answer = await _read(databases, uuid.uuid4(), TODAY - timedelta(days=30))
    assert (answer.status_code, answer.json()["reason"]) == (404, "unknown_user")


async def test_pribadi_reads_the_month_s_questions_and_today_s_apart(
    databases: Databases,
) -> None:
    now = datetime.now(UTC)
    me = await person_who_joined(databases, now - timedelta(minutes=10))
    jakarta_today = datetime.now(ZoneInfo(JAKARTA)).date()
    await add_paid_period(databases, me, jakarta_today.replace(day=1), jakarta_today)
    month_began = datetime.combine(jakarta_today.replace(day=1), time(0, 1), ZoneInfo(JAKARTA))
    await asked_a_model(databases, me, month_began)
    await asked_a_model(databases, me, now - timedelta(minutes=1))
    answer = (await _read(databases, me, TODAY - timedelta(days=60))).json()
    today_only = 2 if jakarta_today.day == 1 else 1  # on the 1st both were today
    assert answer["questions"] == {
        "used": 2,
        "left": 298,
        "back_on": next_month(jakarta_today).isoformat(),
    }
    assert answer["questions_today"]["used"] == today_only
