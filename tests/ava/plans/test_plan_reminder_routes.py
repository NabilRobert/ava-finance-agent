"""The plan reminders' routes (src/ava/api/plan_reminders.py, D138): the bot reads Telegram's
and marks them told; GET /v1/plan carries the web's pop-up until it is closed."""

import uuid
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

import httpx

from ava.agreement import CURRENT_VERSION
from ava.ask.answer import AskServices
from ava.content.reminder_tables import plan_reminders
from ava.plans.reminder_kinds import ReminderKind

from ...conftest import Databases
from ...support.ava_client import ava_client, headers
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
                user_id=user_id, kind=ReminderKind.LAST_DAY, ends_on=today, owed_at=now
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
        "gratis_on": (today + timedelta(days=4)).isoformat(),
    }
    body = {"user_id": str(user_id), "kind": "last_day", "ends_on": today.isoformat()}
    async with ava_client(databases.app, _services()) as client:
        shown = await _pop_up(client, user_id)
        closed = await client.post("/v1/plan/reminder-seen", json=body, headers=headers())
        after = await _pop_up(client, user_id)
    assert (shown, closed.json(), after) == (said, {"status": "seen"}, None)


async def test_telegram_reads_the_reminder_until_it_is_told(databases: Databases) -> None:
    user_id, today = await _ending_today(databases)
    body = {"user_id": str(user_id), "kind": "last_day", "ends_on": today.isoformat()}
    async with ava_client(databases.app, _services()) as client:
        due = (await client.get("/v1/plan-reminders/telegram", headers=headers())).json()
        await client.post("/v1/plan-reminders/told", json=body, headers=headers())
        after = (await client.get("/v1/plan-reminders/telegram", headers=headers())).json()
    mine = [each for each in due if each["user_id"] == str(user_id)]
    assert [(each["telegram_user_id"], each["reminder"]["kind"]) for each in mine] == [
        (TELEGRAM_ID + user_id.int % 1_000_000, "last_day")
    ]
    assert [each for each in after if each["user_id"] == str(user_id)] == []
