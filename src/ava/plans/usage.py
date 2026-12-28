"""What a person has used of their plan (D129): AI questions a model answered, and receipts.

Both are counted in Postgres, so a restart never hands out more. A question counts from the
moment it gets a place in the model's line (`model_questions`), so one still running counts;
one whose answer failed doesn't. A receipt counts once it is stored, as its attach request;
deleting the receipt later doesn't give it back, since the request stays.

What counts toward the person's plan: their own use, and their use in a business made on or
after the day plans started. A business made before then keeps the limits it had (D129).

Two requests at once must not both take the last question or photo, so each takes the
person's lock (`take_turn`) before counting, in the transaction that then writes the row.
The second waits for the first to commit and counts what it wrote.
"""

import uuid
from datetime import date, datetime, time
from typing import Final

from sqlalchemy import ColumnElement, func, or_, select, text
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.content.plan_tables import model_questions
from ava.content.tables import businesses
from ava.limits.budget import BUDGET_ZONE
from ava.metadata.tables import requests
from ava.metadata.vocabulary import RequestKind, RequestStatus
from ava.plans.catalog import Plan
from ava.plans.plan_on import PlanToday

TAKE_TURN = text("SELECT pg_advisory_xact_lock(hashtextextended(:key, 0))")
# A question still running counts, so two at once can't both take the last one; one whose
# answer failed or was refused doesn't, since the person got no answer.
COUNTED: Final = (RequestStatus.RUNNING, RequestStatus.SUCCEEDED)


async def take_turn(connection: AsyncConnection, user_id: uuid.UUID) -> None:
    """Holds the person's plan lock until the transaction ends."""
    await connection.execute(TAKE_TURN, {"key": f"plan:{user_id}"})


def window_start(plan: Plan, today: PlanToday) -> datetime:
    """Where the count begins: the person's own midnight, or the first of their month."""
    first_day = today.today if plan.question_window == "day" else today.today.replace(day=1)
    return datetime.combine(first_day, time(0), today.zone)


def month_start(today: PlanToday) -> datetime:
    return datetime.combine(today.today.replace(day=1), time(0), today.zone)


def made_since(starts_on: date) -> datetime:
    """Businesses have no zone of their own: their start is the operator's (WIB)."""
    return datetime.combine(starts_on, time(0), BUDGET_ZONE)


def _counted_business(
    business_id: ColumnElement[uuid.UUID | None], starts_on: date
) -> ColumnElement[bool]:
    """Everything but use in a business made before plans started, whose limits are its own.
    Written as "not an older business" so use in a business deleted since still counts:
    deleting one gives nothing back."""
    older = select(businesses.c.business_id).where(businesses.c.created_at < made_since(starts_on))
    return or_(business_id.is_(None), business_id.not_in(older))


async def ai_questions_used(
    connection: AsyncConnection, user_id: uuid.UUID, since: datetime, starts_on: date
) -> int:
    used = await connection.scalar(
        select(func.count())
        .select_from(model_questions)
        .join(requests, requests.c.request_id == model_questions.c.request_id)
        .where(
            model_questions.c.user_id == user_id,
            model_questions.c.asked_at >= since,
            requests.c.status.in_(COUNTED),
            _counted_business(model_questions.c.business_id, starts_on),
        )
    )
    return used or 0


async def receipts_used(
    connection: AsyncConnection, user_id: uuid.UUID, since: datetime, starts_on: date
) -> int:
    used = await connection.scalar(
        select(func.count()).where(
            requests.c.user_id == user_id,
            requests.c.kind == RequestKind.ATTACH,
            requests.c.status == RequestStatus.SUCCEEDED,
            requests.c.started_at >= since,
            _counted_business(requests.c.business_id, starts_on),
        )
    )
    return used or 0


async def note_model_question(
    connection: AsyncConnection,
    request_id: uuid.UUID,
    user_id: uuid.UUID,
    business_id: uuid.UUID | None,
    now: datetime,
) -> None:
    await connection.execute(
        model_questions.insert().values(
            request_id=request_id, user_id=user_id, business_id=business_id, asked_at=now
        )
    )
