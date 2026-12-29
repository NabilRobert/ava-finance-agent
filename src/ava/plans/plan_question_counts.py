"""Counting how plan messages were answered (D147): a number per day, topic and outcome,
never the message. The topics often picked from the menu, or reaching the model, are the
ones whose words are missing; a PR adds them (brief: "getting better after launch").

- answered: the reader read it and code answered at once;
- picked: the person picked the topic from the menu (or "menu", answered: the menu shown);
- to_model: a message with a plan word that the reader couldn't read went to the model.
"""

from datetime import date
from typing import Final, Literal

from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.content.plan_tables import plan_question_counts
from ava.parsing.plan_questions import PlanTopic

type CountedOutcome = Literal["answered", "picked", "to_model"]
type CountedTopic = PlanTopic | Literal["menu", "unread"]
MENU_TOPIC: Final = "menu"
UNREAD_TOPIC: Final = "unread"  # its topic is what the model was asked, so unknown here


async def count_plan_answer(
    connection: AsyncConnection, day: date, topic: CountedTopic, outcome: CountedOutcome
) -> None:
    """One more for the day's topic and outcome."""
    statement = insert(plan_question_counts).values(
        day=day, topic=str(topic), outcome=outcome, count=1
    )
    await connection.execute(
        statement.on_conflict_do_update(
            index_elements=["day", "topic", "outcome"],
            set_={"count": plan_question_counts.c.count + 1},
        )
    )
