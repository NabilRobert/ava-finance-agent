"""Tanya's plan counts (D147): how its plan messages were answered, a number per day, topic
and outcome (ava/plans/plan_question_counts.py), never the text or the person.

The chats count their own answers through the API. A chat answers a plan message itself, so
one that reaches Tanya is one the chat couldn't read, and nothing is counted twice.

- A plan line is "answered", per topic, or under "menu" for the plan named alone.
- A message with a plan word that no plan line answers is "to_model" under "unread": the
  word lists' misses, the sentences worth reading again.
"""

from datetime import UTC, datetime

from sqlalchemy.ext.asyncio import AsyncConnection

from ava.ask.plain_tokens import normalized
from ava.metadata.vocabulary import Route
from ava.parsing.plan_question_lexicon import holds_a_plan_word
from ava.parsing.plan_questions import read_plan_message
from ava.parsing.plan_words import PLAN_WORDS
from ava.payments.admin_filters import admins_day
from ava.plans.plan_question_counts import (
    MENU_TOPIC,
    UNREAD_TOPIC,
    CountedTopic,
    count_plan_answer,
)


async def count_plan_route(connection: AsyncConnection, asked: str, route: Route) -> None:
    """Counts a plan line, or a plan word headed past the plan lines; nothing otherwise. Run
    only once plans apply: before then plan questions are routed as they always were."""
    day = admins_day(datetime.now(UTC))
    if route is Route.PLAN_QUESTION:
        message = read_plan_message(asked)
        topics: list[CountedTopic] = [MENU_TOPIC]  # the plan named alone
        if message is not None and not message.is_menu:
            topics = [question.topic for question in message.questions]
        for topic in topics:
            await count_plan_answer(connection, day, topic, "answered")
        return
    if route is Route.AGENT and _names_a_plan_word(asked):
        await count_plan_answer(connection, day, UNREAD_TOPIC, "to_model")


def _names_a_plan_word(text: str) -> bool:
    said = normalized(text)
    for language, words in PLAN_WORDS.items():
        if holds_a_plan_word(said, frozenset(words), language):
            return True
    return False
