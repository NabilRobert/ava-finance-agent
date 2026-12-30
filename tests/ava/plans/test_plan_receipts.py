"""The plans' receipts limit at the door (src/ava/entries/attach.py `_check_plan`, D129):
the plan keeps its number of receipt photos a month, and the next is refused with the day they
come back.
Unset, nothing changes for anyone."""

import uuid
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta

import httpx

from ava.plans.catalog import PLANS, PlanName

from ...conftest import Databases
from ...support.ava_client import attach_form, ava_client, headers, jpeg
from ...support.plans import person_who_joined, stored_receipt
from ...support.scripted_model import failing_model, services_with

MONTH_RECEIPTS = PLANS[PlanName.PRIBADI].receipts_per_month


def _first_of_next_month(today: date) -> date:
    return (today.replace(day=1) + timedelta(days=32)).replace(day=1)


async def _newcomer_with_month_used(databases: Databases) -> uuid.UUID:
    """Someone in their free month (D160), with this month's receipts all kept."""
    now = datetime.now(UTC)
    me = await person_who_joined(databases, now - timedelta(minutes=5))
    for _ in range(MONTH_RECEIPTS):
        await stored_receipt(databases, me, now - timedelta(minutes=1))
    return me


async def _attach(
    databases: Databases, user_id: uuid.UUID, starts_on: date | None
) -> httpx.Response:
    services = replace(services_with(failing_model()), plans_start_on=starts_on)
    files = {"file": ("r.jpg", jpeg(64, 64), "image/jpeg")}
    async with ava_client(databases.app, services) as client:
        return await client.post(
            "/v1/attachments", data=attach_form(user_id), files=files, headers=headers()
        )


async def test_a_receipt_past_the_months_is_refused_with_the_day_they_come_back(
    databases: Databases,
) -> None:
    me = await _newcomer_with_month_used(databases)
    started = datetime.now(UTC).date() - timedelta(days=40)
    refused = await _attach(databases, me, started)
    assert refused.status_code == 429
    assert refused.json()["reason"] == "receipt_limit"
    # Jakarta and UTC can sit on either side of midnight: either first of the month is right.
    today_utc = datetime.now(UTC).date()
    nearby = {_first_of_next_month(today_utc), _first_of_next_month(today_utc + timedelta(days=1))}
    assert date.fromisoformat(refused.json()["back_on"]) in nearby


async def test_with_plans_unset_the_same_receipt_is_kept(databases: Databases) -> None:
    me = await _newcomer_with_month_used(databases)
    assert (await _attach(databases, me, None)).status_code == 200


async def test_with_plans_starting_later_the_same_receipt_is_kept(databases: Databases) -> None:
    me = await _newcomer_with_month_used(databases)
    later = datetime.now(UTC).date() + timedelta(days=30)
    assert (await _attach(databases, me, later)).status_code == 200
