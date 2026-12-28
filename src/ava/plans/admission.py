"""The plans' limits, checked where the use happens (D129): before a model answers a
question, and before a receipt is stored.

Each check gives nothing to do, `None`, when plans haven't started, or when the request is
in a business made before they started: those keep the limits they had. Otherwise it takes
the person's lock, counts, and refuses past the plan's number with the day the questions or
receipts come back, so the reply can say when.
"""

import uuid
from datetime import date, datetime, time, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.content.tables import businesses
from ava.metadata.vocabulary import RefusalReason
from ava.plans.allowance import QuestionCounts, allowance_today
from ava.plans.catalog import PLANS, Plan
from ava.plans.plan_on import PlanToday, plan_on
from ava.plans.usage import (
    ai_questions_used,
    made_since,
    month_start,
    receipts_used,
    take_turn,
    window_start,
)
from ava.request.gates import RefusedError


def next_month(today: date) -> date:
    return date(today.year + 1, 1, 1) if today.month == 12 else date(today.year, today.month + 1, 1)


def questions_back_on(plan: Plan, today: date) -> date:
    return today + timedelta(days=1) if plan.question_window == "day" else next_month(today)


async def is_older_business(
    connection: AsyncConnection, business_id: uuid.UUID | None, starts_on: date
) -> bool:
    """A business made before plans started, which keeps the limits it had."""
    if business_id is None:
        return False
    made = await connection.scalar(
        select(businesses.c.created_at).where(businesses.c.business_id == business_id)
    )
    return made is not None and made < made_since(starts_on)


async def is_newer_business(
    connection: AsyncConnection, business_id: uuid.UUID, starts_on: date | None
) -> bool:
    """A business made since plans started, which can't invite people while Usaha is hidden
    (D131). Before plans start, none is."""
    if starts_on is None:
        return False
    made = await connection.scalar(
        select(businesses.c.created_at).where(businesses.c.business_id == business_id)
    )
    return made is not None and made >= made_since(starts_on)


async def plan_that_applies(
    connection: AsyncConnection,
    user_id: uuid.UUID,
    business_id: uuid.UUID | None,
    now: datetime,
    starts_on: date | None,
) -> PlanToday | None:
    """The asker's plan for this request; None when no plan limit applies to it."""
    if starts_on is None or await is_older_business(connection, business_id, starts_on):
        return None
    return await plan_on(connection, user_id, now, starts_on)


async def question_counts(
    connection: AsyncConnection, user_id: uuid.UUID, today: PlanToday, starts_on: date
) -> QuestionCounts:
    plan = PLANS[today.plan]
    in_window = await ai_questions_used(connection, user_id, window_start(plan, today), starts_on)
    midnight = datetime.combine(today.today, time(0), today.zone)
    return QuestionCounts(
        in_window, await ai_questions_used(connection, user_id, midnight, starts_on)
    )


async def admit_ai_question(
    connection: AsyncConnection, user_id: uuid.UUID, today: PlanToday, starts_on: date
) -> None:
    """Refuses a question a model would answer once today's allowance is used
    (plans/allowance.py), with the day more come back."""
    await take_turn(connection, user_id)
    counts = await question_counts(connection, user_id, today, starts_on)
    allowed = allowance_today(PLANS[today.plan], counts, today.today)
    if allowed.left_today <= 0:
        raise RefusedError(allowed.refusal, allowed.back_on)


async def admit_receipt(
    connection: AsyncConnection, user_id: uuid.UUID, today: PlanToday, starts_on: date
) -> None:
    """Refuses a receipt once the month's receipts are used."""
    plan = PLANS[today.plan]
    await take_turn(connection, user_id)
    used = await receipts_used(connection, user_id, month_start(today), starts_on)
    if used >= plan.receipts_per_month:
        raise RefusedError(RefusalReason.RECEIPT_LIMIT, next_month(today.today))
