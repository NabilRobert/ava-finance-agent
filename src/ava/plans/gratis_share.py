"""Gratis people together spend at most half of today's model budget (D129): past it they
are told questions are back tomorrow, while Pribadi goes on. The quarter any one person may
spend (limits/budget.py: ensure_fair_share) stays for everyone.

One query, run only for a Gratis asker and only when a model is about to run: today's (WIB,
the budget's day) step costs of requests by people on Gratis. "On Gratis" is the same rule
as plan_on, written as SQL over the budget's day; a person far from WIB may be counted on
the plan of the day before or after for a few hours, a small blur on a shared total.
A business made before plans started is left out, as its limits are its own.
"""

from datetime import UTC, date, datetime, time
from typing import Final

from sqlalchemy import ColumnElement, exists, func, not_, or_, select
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.content.plan_tables import paid_periods
from ava.content.tables import businesses, users
from ava.limits.budget import BUDGET_ZONE, budget_today, spend_day
from ava.metadata.tables import requests, steps
from ava.metadata.vocabulary import RefusalReason
from ava.plans.admission import plan_that_applies
from ava.plans.catalog import PlanName
from ava.plans.plan_on import GRACE, last_day_of_month_from
from ava.plans.usage import made_since
from ava.request.gates import RefusedError
from ava.request.recording import Recorder

GRATIS_SHARE: Final = 0.5  # of today's slice, for everyone on Gratis together


def _on_pribadi(today: date, starts_on: date) -> ColumnElement[bool]:
    """The person behind `requests.user_id` is on Pribadi today: paid, or the free month,
    or the grace after either."""
    paid = exists().where(
        paid_periods.c.user_id == requests.c.user_id,
        paid_periods.c.plan == PlanName.PRIBADI,
        paid_periods.c.first_day <= today,
        paid_periods.c.last_day >= today - GRACE,
    )
    in_free_month = today <= last_day_of_month_from(starts_on) + GRACE
    joined_before = exists().where(
        users.c.user_id == requests.c.user_id,
        users.c.created_at < datetime.combine(starts_on, time(0), BUDGET_ZONE),
    )
    return or_(paid, joined_before) if in_free_month else paid


async def gratis_spent_today(connection: AsyncConnection, now: datetime, starts_on: date) -> int:
    """What everyone on Gratis spent today, from their requests' steps."""
    today = spend_day(now)
    older = select(businesses.c.business_id).where(businesses.c.created_at < made_since(starts_on))
    total = await connection.scalar(
        select(func.coalesce(func.sum(steps.c.estimated_cost_microusd), 0))
        .join(requests, requests.c.request_id == steps.c.request_id)
        .where(
            steps.c.started_at >= datetime.combine(today, time(0), BUDGET_ZONE),
            requests.c.user_id.is_not(None),
            or_(requests.c.business_id.is_(None), requests.c.business_id.not_in(older)),
            not_(_on_pribadi(today, starts_on)),
        )
    )
    return int(total or 0)


async def ensure_gratis_share_for(
    connection: AsyncConnection, recorder: Recorder, budget_usd: float, starts_on: date | None
) -> None:
    """The Gratis half for a model call outside Ask (the categoriser's guess): checked only
    for someone on Gratis, in a request their plan applies to."""
    now = datetime.now(UTC)
    plan = await plan_that_applies(
        connection, recorder.user_id, recorder.business_id, now, starts_on
    )
    if plan is None or plan.plan != PlanName.GRATIS or starts_on is None:
        return
    await ensure_gratis_share(connection, budget_usd, now, starts_on)


async def ensure_gratis_share(
    connection: AsyncConnection, budget_usd: float, now: datetime, starts_on: date
) -> None:
    """Refuses a Gratis person's model call once Gratis has spent half of today's slice."""
    today = await budget_today(connection, budget_usd, now)
    if await gratis_spent_today(connection, now, starts_on) >= today.slice * GRATIS_SHARE:
        raise RefusedError(RefusalReason.DAILY_LIMIT)
