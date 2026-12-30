"""The plan reminders' routes (src/ava/api/plan_reminders.py, D138): the bot reads Telegram's
and marks them told; GET /v1/plan carries the web's pop-up until it is closed."""

import uuid
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from typing import get_args
from zoneinfo import ZoneInfo

import httpx
import pytest

from ava.agreement import CURRENT_VERSION
from ava.ask.answer import AskServices
from ava.content.reminder_tables import plan_reminders
from ava.plans.reminder_kinds import ReminderKind
from ava_client import AvaClient
from ava_client.plan_reminders import (
    PlanReminderJson,
    PlanReminders,
    ReminderKindName,
    TelegramPlanReminderResponse,
)

from ...conftest import Databases
from ...support.ava_client import CALLER_KEY, ava_client, headers
from ...support.days_told import days_told_to
from ...support.payments import TELEGRAM_ID, add_telegram
from ...support.plans import JAKARTA, add_paid_period, person_who_joined
from ...support.scripted_model import failing_model, services_with


async def _ending_today(databases: Databases) -> tuple[uuid.UUID, date]:
    """Someone on Telegram whose Pribadi ends today, owed its last-day reminder."""
    now = datetime.now(UTC)
    today = now.astimezone(ZoneInfo(JAKARTA)).date()
    user_id = await person_who_joined(databases, now - timedelta(days=40))
    await add_paid_period(databases, user_id, today - timedelta(days=30), today)
    await add_telegram(databases, user_id, "Contoh Orang", CURRENT_VERSION)
    async with databases.owner.begin() as connection:
        await connection.execute(
            plan_reminders.insert().values(
                user_id=user_id,
                kind=ReminderKind.LAST_DAY,
                ends_on=today,
                owed_at=now,
                owed_on=today,
            )
        )
    return user_id, today


def _services() -> AskServices:
    starts_on = datetime.now(UTC).date() - timedelta(days=60)
    return replace(services_with(failing_model()), plans_start_on=starts_on)


async def _pop_up(client: httpx.AsyncClient, user_id: uuid.UUID) -> object:
    answer = await client.get("/v1/plan", params={"user_id": str(user_id)}, headers=headers())
    return answer.json()["reminder"]


async def test_the_plan_carries_the_pop_up_until_it_is_closed(databases: Databases) -> None:
    user_id, today = await _ending_today(databases)
    said = {
        "kind": "last_day",
        "ends_on": today.isoformat(),
        "frozen_on": (today + timedelta(days=4)).isoformat(),
        "deleted_on": (today + timedelta(days=34)).isoformat(),
        "restarted_at": None,
        "is_free_month_used": False,
        "first_day": (today - timedelta(days=30)).isoformat(),  # the paid period ending today
    }
    body = {"user_id": str(user_id), "kind": "last_day", "ends_on": today.isoformat()}
    async with ava_client(databases.app, _services()) as client:
        shown = await _pop_up(client, user_id)
        closed = await client.post("/v1/plan/reminder-seen", json=body, headers=headers())
        after = await _pop_up(client, user_id)
    assert (shown, closed.json(), after) == (said, {"status": "seen"}, None)


async def test_telegram_reads_the_reminder_until_it_is_told(databases: Databases) -> None:
    user_id, _ = await _ending_today(databases)
    async with ava_client(databases.app, _services()) as http:
        reminders = PlanReminders(AvaClient(http, CALLER_KEY, "telegram"))
        due = _theirs(await reminders.due_on_telegram(), user_id)
        await reminders.told(str(user_id), due[0]["reminder"], is_delivered=True)
        after = _theirs(await reminders.due_on_telegram(), user_id)
    telegram_id = TELEGRAM_ID + user_id.int % 1_000_000
    assert [(each["telegram_user_id"], each["reminder"]["kind"]) for each in due] == [
        (telegram_id, "last_day")
    ]
    assert after == []


@pytest.mark.parametrize(("is_delivered", "days"), [(True, 1), (False, 0)])
async def test_a_last_warning_counts_only_when_telegram_delivered_it(
    databases: Databases, is_delivered: bool, days: int
) -> None:
    user_id, today = await _ending_today(databases)
    warning = PlanReminderJson(
        kind="before_deletion",
        ends_on=today.isoformat(),
        frozen_on=today.isoformat(),
        deleted_on=(today + timedelta(days=7)).isoformat(),
        restarted_at=None,
        is_free_month_used=False,
        first_day=None,
    )
    async with ava_client(databases.app, _services()) as http:
        reminders = PlanReminders(AvaClient(http, CALLER_KEY, "telegram"))
        await reminders.told(str(user_id), warning, is_delivered=is_delivered)
    assert len(await days_told_to(databases, user_id)) == days


def _theirs(
    due: list[TelegramPlanReminderResponse], user_id: uuid.UUID
) -> list[TelegramPlanReminderResponse]:
    """Other tests' people may be owed one too: the shared database keeps them."""
    return [each for each in due if each["user_id"] == str(user_id)]


def test_the_client_and_ava_name_the_same_reminders() -> None:
    assert set(get_args(ReminderKindName.__value__)) == {kind.value for kind in ReminderKind}
