"""How plan messages were answered, on Yosan at work (D150): each topic's counts in the
window's whole days, nothing when a person or a channel is picked, and admin only.

Every count here is made up for the test.
"""

from datetime import UTC, date, datetime, timedelta

import httpx

from ava.content.plan_tables import plan_question_counts
from ava.payments.admin_filters import admins_day

from ...conftest import Databases
from ...support.activity_json import ActivityJson, PlanQuestionsJson
from ...support.ava_client import admin_headers, ava_client, headers

DASHBOARD = "/v1/admin/activity"
TODAY = admins_day(datetime.now(UTC))


async def _counted(databases: Databases, day: date, topic: str, outcome: str, count: int) -> None:
    async with databases.owner.begin() as connection:
        await connection.execute(
            plan_question_counts.insert().values(day=day, topic=topic, outcome=outcome, count=count)
        )


async def _plan_questions(client: httpx.AsyncClient, **params: str) -> PlanQuestionsJson | None:
    response = await client.get(DASHBOARD, params=params, headers=admin_headers())
    assert response.status_code == 200, response.text
    page: ActivityJson = response.json()
    return page["ai_share"]["plan_questions"]


async def test_each_topic_counts_its_outcomes_most_first(databases: Databases) -> None:
    await _counted(databases, TODAY, "price", "answered", 3)
    await _counted(databases, TODAY, "price", "picked", 1)
    await _counted(databases, TODAY, "how_to_pay", "answered", 2)
    await _counted(databases, TODAY, "menu", "answered", 1)
    await _counted(databases, TODAY, "unread", "to_model", 1)
    async with ava_client(databases.app) as client:
        counted = await _plan_questions(client)
    assert counted is not None
    assert counted["topics"] == [
        {"topic": "price", "answered": 3, "picked": 1, "to_model": 0},
        {"topic": "how_to_pay", "answered": 2, "picked": 0, "to_model": 0},
        {"topic": "menu", "answered": 1, "picked": 0, "to_model": 0},
        {"topic": "unread", "answered": 0, "picked": 0, "to_model": 1},
    ]


async def test_the_window_counts_whole_days_from_its_first(databases: Databases) -> None:
    week_start = admins_day(datetime.now(UTC) - timedelta(hours=24 * 7))
    await _counted(databases, week_start, "price", "answered", 1)
    await _counted(databases, week_start - timedelta(days=1), "price", "answered", 5)
    await _counted(databases, TODAY, "price", "answered", 2)
    async with ava_client(databases.app) as client:
        week = await _plan_questions(client, hours=str(24 * 7))
        day = await _plan_questions(client, hours="1")
    assert week is not None and day is not None
    assert (week["since_day"], week["topics"][0]["answered"]) == (week_start.isoformat(), 3)
    assert day["topics"][0]["answered"] == 2


async def test_a_window_with_no_plan_question_lists_no_topic(databases: Databases) -> None:
    async with ava_client(databases.app) as client:
        counted = await _plan_questions(client)
    assert counted is not None and counted["topics"] == []


async def test_a_person_or_a_channel_picked_shows_no_plan_line(databases: Databases) -> None:
    await _counted(databases, TODAY, "price", "answered", 1)
    async with ava_client(databases.app) as client:
        for_a_person = await _plan_questions(client, user_id="00000000-0000-0000-0000-000000000001")
        on_whatsapp = await _plan_questions(client, channel="whatsapp")
    assert (for_a_person, on_whatsapp) == (None, None)


async def test_the_plan_line_is_refused_without_the_admin_key(databases: Databases) -> None:
    async with ava_client(databases.app) as client:
        response = await client.get(DASHBOARD, headers=headers())
    assert response.status_code in (401, 403)
