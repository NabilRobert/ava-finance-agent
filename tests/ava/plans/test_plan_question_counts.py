"""Plan answers are counted per day, topic and outcome, a number only (D147)."""

from datetime import date

import pytest
from sqlalchemy import select

from ava.content.plan_tables import plan_question_counts
from ava.parsing.plan_questions import PlanTopic
from ava.plans.plan_question_counts import MENU_TOPIC, count_plan_answer
from ava_client.payments import MENU_COUNTED_AS

from ...conftest import Databases
from ...support.ava_client import CALLER_KEY, ava_client, headers

DAY = date(2027, 3, 1)


async def _counts(databases: Databases) -> list[tuple[str, str, int]]:
    query = select(
        plan_question_counts.c.topic,
        plan_question_counts.c.outcome,
        plan_question_counts.c.count.label("times"),  # a row has its own count()
    ).order_by(plan_question_counts.c.topic, plan_question_counts.c.outcome)
    async with databases.app.connect() as connection:
        return [(row.topic, row.outcome, row.times) for row in await connection.execute(query)]


async def test_answering_the_same_topic_twice_counts_two(databases: Databases) -> None:
    for _ in range(2):
        async with databases.app.begin() as connection:
            await count_plan_answer(connection, DAY, PlanTopic.PRICE, "answered")
    assert await _counts(databases) == [("price", "answered", 2)]


async def test_each_outcome_and_topic_is_counted_apart(databases: Databases) -> None:
    async with databases.app.begin() as connection:
        await count_plan_answer(connection, DAY, PlanTopic.PRICE, "answered")
        await count_plan_answer(connection, DAY, PlanTopic.PRICE, "picked")
        await count_plan_answer(connection, DAY, "unread", "to_model")
    assert await _counts(databases) == [
        ("price", "answered", 1),
        ("price", "picked", 1),
        ("unread", "to_model", 1),
    ]


async def test_a_chat_adds_a_count_through_ava(databases: Databases) -> None:
    body = {"topic": "price", "outcome": "picked"}
    async with ava_client(databases.app) as client:
        answered = await client.post("/v1/plan-questions/counted", json=body, headers=headers())
    assert answered.json() == {"status": "counted"}
    assert [(topic, outcome) for topic, outcome, _ in await _counts(databases)] == [
        ("price", "picked")
    ]


@pytest.mark.parametrize(
    ("body", "caller_key", "status"),
    [
        ({"topic": "price", "outcome": "guessed"}, CALLER_KEY, 422),
        ({"topic": "netflix", "outcome": "answered"}, CALLER_KEY, 422),
        ({"topic": "price", "outcome": "answered"}, None, 401),
    ],
)
async def test_an_unknown_topic_or_outcome_or_caller_counts_nothing(
    databases: Databases, body: dict[str, str], caller_key: str | None, status: int
) -> None:
    async with ava_client(databases.app) as client:
        answered = await client.post(
            "/v1/plan-questions/counted", json=body, headers=headers(caller_key=caller_key)
        )
    assert answered.status_code == status
    assert await _counts(databases) == []


def test_the_chats_count_the_menu_under_avas_own_name_for_it() -> None:
    assert MENU_COUNTED_AS == MENU_TOPIC
