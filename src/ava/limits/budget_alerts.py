"""The admin's budget alerts (D65), sent by the daily purge job (`ava purge`, owner login).

- Spending at 80% or more of the month's budget, and at all of it: a heads-up, repeated
  each day it stays true.
- Today's slice used up before 18:00 WIB on each of the last three full days: people were
  turned away most of those days, a sign to raise the budget.

The time a slice ran out is the day's first `budget_exhausted` refusal (requests table):
spend itself is kept per day, not per call. Alerts hold amounts and dates only.
"""

from datetime import datetime, time, timedelta
from typing import Final

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.limits.budget import BUDGET_ZONE, MICROUSD_PER_USD, spend_day, spent_this_month
from ava.metadata.tables import requests
from ava.metadata.vocabulary import RefusalReason

NEARLY_SPENT_SHARE: Final = 0.8
EARLY_PAUSE_BEFORE: Final = time(18, 0)  # WIB: a slice gone by then shut Ask most of the day
EARLY_PAUSE_DAYS: Final = 3


def month_alert(spent_microusd: int, budget_usd: float) -> str | None:
    budget = budget_usd * MICROUSD_PER_USD
    share = spent_microusd / budget if budget else 1.0
    spent_usd = spent_microusd / MICROUSD_PER_USD
    if share >= 1:
        return (
            f"💸 Yosan has spent all of this month's ${budget_usd:g} model budget "
            f"(${spent_usd:.2f})."
        )
    if share >= NEARLY_SPENT_SHARE:
        return (
            f"💸 Yosan has spent {share:.0%} of this month's ${budget_usd:g} model budget "
            f"(${spent_usd:.2f})."
        )
    return None


async def _first_pause(
    connection: AsyncConnection, start: datetime, end: datetime
) -> datetime | None:
    return await connection.scalar(
        select(func.min(requests.c.started_at)).where(
            requests.c.refusal_reason == RefusalReason.BUDGET_EXHAUSTED,
            requests.c.started_at >= start,
            requests.c.started_at < end,
        )
    )


async def paused_early_every_day(connection: AsyncConnection, now: datetime) -> bool:
    """True when each of the last three full days ran out of its slice before 18:00 WIB."""
    today = spend_day(now)
    for days_back in range(1, EARLY_PAUSE_DAYS + 1):
        day = today - timedelta(days=days_back)
        start = datetime.combine(day, time(0), BUDGET_ZONE)
        first = await _first_pause(connection, start, start + timedelta(days=1))
        if first is None or first.astimezone(BUDGET_ZONE).time() >= EARLY_PAUSE_BEFORE:
            return False
    return True


async def budget_alerts(connection: AsyncConnection, budget_usd: float, now: datetime) -> list[str]:
    alerts: list[str] = []
    month = month_alert(await spent_this_month(connection, now), budget_usd)
    if month is not None:
        alerts.append(month)
    if await paused_early_every_day(connection, now):
        alerts.append(
            f"💸 Yosan's daily share of the ${budget_usd:g} budget ran out before 18:00 on each "
            f"of the last {EARLY_PAUSE_DAYS} days: questions were refused for the rest of "
            "those days. Consider raising AVA_MONTHLY_BUDGET_USD."
        )
    return alerts
