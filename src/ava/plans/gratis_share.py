"""The budget's shares under the plans (D129). One person may spend their plan's share of
today's slice (limits/budget.py: ensure_fair_share): the quarter everyone had, or half on
Pribadi. Gratis people together spend at most half of today's slice: past it they are told
questions are back tomorrow, while Pribadi goes on.

One query, run only for a Gratis asker and only when a model is about to run: today's (WIB,
the budget's day) step costs of requests by people on Gratis. "On Gratis" is the same rule
as plan_on, written as SQL over the budget's day; a person far from WIB may be counted on
the plan of the day before or after for a few hours, a small blur on a shared total.
A business made before plans started is left out, as its limits are its own.
"""

import uuid
from dataclasses import dataclass
from datetime import UTC, date, datetime, time
from typing import Final

from sqlalchemy import ColumnElement, Date, cast, exists, func, not_, or_, select
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.content.plan_tables import paid_periods
from ava.content.tables import businesses, users
from ava.limits.budget import (
    BUDGET_ZONE,
    FAIR_SHARE,
    budget_today,
    ensure_fair_share,
    spend_day,
)
from ava.metadata.tables import requests, steps
from ava.metadata.vocabulary import RefusalReason
from ava.people.default_zone import DEFAULT_TIME_ZONE
from ava.plans.admission import plan_that_applies
from ava.plans.catalog import PLANS, PlanName
from ava.plans.plan_on import GRACE, PlanToday, last_day_of_month_from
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
    # The day they joined in their own zone, as plan_on reads it (bug 166).
    zone = func.coalesce(users.c.time_zone, DEFAULT_TIME_ZONE)
    joined_on = cast(func.timezone(zone, users.c.created_at), Date)
    joined_before = exists().where(users.c.user_id == requests.c.user_id, joined_on < starts_on)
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


@dataclass(frozen=True)
class ShareCheck:
    """One model call, as the budget's shares see it."""

    user_id: uuid.UUID
    budget_usd: float
    now: datetime
    starts_on: date | None  # when plans start; None: never set


async def ensure_shares(
    connection: AsyncConnection, check: ShareCheck, plan: PlanToday | None
) -> None:
    """The person's share of today's slice: a quarter, or their plan's (half on Pribadi);
    then, on Gratis, Gratis's half together. `plan`: None when no plan applies."""
    share = FAIR_SHARE if plan is None else PLANS[plan.plan].fair_share
    await ensure_fair_share(connection, check.budget_usd, check.user_id, check.now, share)
    if plan is not None and plan.plan == PlanName.GRATIS and check.starts_on is not None:
        await ensure_gratis_share(connection, check.budget_usd, check.now, check.starts_on)


async def ensure_shares_for(
    connection: AsyncConnection, recorder: Recorder, budget_usd: float, starts_on: date | None
) -> None:
    """The shares for a model call outside Ask (the categoriser's guess), under the plan
    that applies to the request, if any."""
    now = datetime.now(UTC)
    plan = await plan_that_applies(
        connection, recorder.user_id, recorder.business_id, now, starts_on
    )
    await ensure_shares(connection, ShareCheck(recorder.user_id, budget_usd, now, starts_on), plan)


async def ensure_gratis_share(
    connection: AsyncConnection, budget_usd: float, now: datetime, starts_on: date
) -> None:
    """Refuses a Gratis person's model call once Gratis has spent half of today's slice."""
    today = await budget_today(connection, budget_usd, now)
    if await gratis_spent_today(connection, now, starts_on) >= today.slice * GRATIS_SHARE:
        raise RefusedError(RefusalReason.DAILY_LIMIT)
