"""How plan messages were answered, for "Yosan at work" (D150, from D147's counts).

plan_question_counts keeps one number per day, topic and outcome, and nothing about the
person, the request or the chat. So this follows only the page's window, as whole days on
the admin's clock from the day the window starts, and gives nothing when a person or a
channel is picked: the counts can't say whose or where. It is its own line, never mixed
into the share of questions, whose window starts at an hour, not a day.
"""

from collections import defaultdict
from typing import get_args

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.activity.ai_share import ShareFilter
from ava.api.activity_models import PlanQuestionsResponse, PlanTopicCountResponse
from ava.content.plan_tables import plan_question_counts
from ava.payments.admin_filters import admins_day
from ava.plans.plan_question_counts import CountedOutcome

OUTCOMES: tuple[CountedOutcome, ...] = get_args(CountedOutcome.__value__)


def _topic_row(topic: str, counts: dict[str, int]) -> PlanTopicCountResponse:
    return PlanTopicCountResponse(
        topic=topic,
        answered=counts.get("answered", 0),
        picked=counts.get("picked", 0),
        to_model=counts.get("to_model", 0),
    )


def _total(row: PlanTopicCountResponse) -> int:
    return row.answered + row.picked + row.to_model


async def plan_questions(
    connection: AsyncConnection, share_filter: ShareFilter
) -> PlanQuestionsResponse | None:
    """Each topic's counts since the window's first day, most first; None when the page
    is narrowed to a person or a channel."""
    if share_filter.user_id is not None or share_filter.channel is not None:
        return None
    since_day = admins_day(share_filter.since)
    table = plan_question_counts
    rows = await connection.execute(
        select(table.c.topic, table.c.outcome, func.sum(table.c.count))
        .where(table.c.day >= since_day, table.c.outcome.in_(OUTCOMES))
        .group_by(table.c.topic, table.c.outcome)
    )
    by_topic: defaultdict[str, dict[str, int]] = defaultdict(dict)
    for topic, outcome, count in rows:
        by_topic[topic][outcome] = int(count)
    topics = [_topic_row(topic, counts) for topic, counts in by_topic.items()]
    topics.sort(key=lambda row: (-_total(row), row.topic))
    return PlanQuestionsResponse(since_day=since_day, topics=topics)
