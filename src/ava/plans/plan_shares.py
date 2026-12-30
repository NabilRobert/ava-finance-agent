"""The budget's shares under the plans (D129). One person may spend their plan's share of
today's slice (limits/budget.py: ensure_fair_share): half on Pribadi, or the quarter everyone
had while no plan applies.

Before D160 people on the free plan also shared one half of today's slice between them; with
no free plan that cap went with it.
"""

import uuid
from dataclasses import dataclass
from datetime import UTC, date, datetime

from sqlalchemy.ext.asyncio import AsyncConnection

from ava.limits.budget import FAIR_SHARE, ensure_fair_share
from ava.plans.admission import plan_that_applies
from ava.plans.catalog import PLANS
from ava.plans.plan_on import PlanToday
from ava.request.recording import Recorder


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
    """The person's share of today's slice: their plan's, or a quarter while no plan applies
    (`plan` is None then)."""
    share = FAIR_SHARE if plan is None else PLANS[plan.plan].fair_share
    await ensure_fair_share(connection, check.budget_usd, check.user_id, check.now, share)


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
