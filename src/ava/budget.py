"""The spending cap on paid model calls: a monthly budget spent as a daily slice (D65,
amending N1 and D15's lifetime $3).

Spend is counted in `model_spend`, a running total per day that holds no owner, so
deleting a person never makes money already spent disappear. Days and months are the
operator's (WIB, as the daily summaries' server): the month starts on the 1st at 00:00 WIB.

Each day may spend what's left of the month divided by the days left, today included, so
an early rush pauses Ask until midnight instead of for the rest of the month. Once today's
slice is used, every model call is refused as `budget_exhausted`, and people are told
questions are back tomorrow. That's also true when the month runs out: the last day's
slice is all that's left. Entries still save; categorising falls back to Lainnya.
"""

import calendar
from dataclasses import dataclass
from datetime import date, datetime
from typing import Final
from zoneinfo import ZoneInfo

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.content.tables import model_spend
from ava.gates import RefusedError
from ava.metadata.vocabulary import RefusalReason

MICROUSD_PER_USD: Final = 1_000_000
BUDGET_ZONE: Final = ZoneInfo("Asia/Jakarta")  # the operator's days (WIB)


@dataclass(frozen=True)
class BudgetToday:
    """Where today stands, in micro-dollars."""

    month_budget: int
    spent_before_today: int  # this month, before today
    spent_today: int
    days_left: int  # in the month, today included

    @property
    def slice(self) -> int:
        """What today may spend: what's left of the month over the days left."""
        return max(self.month_budget - self.spent_before_today, 0) // self.days_left

    @property
    def is_used_up(self) -> bool:
        return self.spent_today >= self.slice


def spend_day(now: datetime) -> date:
    """The operator's day a spend belongs to."""
    return now.astimezone(BUDGET_ZONE).date()


def _days_left(today: date) -> int:
    """Days left in the month, today included."""
    return calendar.monthrange(today.year, today.month)[1] - today.day + 1


async def _spent(connection: AsyncConnection, first: date | None, before: date | None) -> int:
    query = select(func.coalesce(func.sum(model_spend.c.spent_microusd), 0))
    if first is not None:
        query = query.where(model_spend.c.day >= first)
    if before is not None:
        query = query.where(model_spend.c.day < before)
    # Postgres sums a bigint column into a numeric, which arrives as a Decimal: JSON can't
    # write one, and the suite's summary crashed on it.
    return int(await connection.scalar(query) or 0)


async def budget_today(
    connection: AsyncConnection, budget_usd: float, now: datetime
) -> BudgetToday:
    today = spend_day(now)
    month_start = today.replace(day=1)
    return BudgetToday(
        month_budget=round(budget_usd * MICROUSD_PER_USD),
        spent_before_today=await _spent(connection, month_start, today),
        spent_today=await _spent(connection, today, None),
        days_left=_days_left(today),
    )


async def spent_microusd(connection: AsyncConnection) -> int:
    """Everything ever spent: what the eval runs and benchmarks measure their cost from."""
    return await _spent(connection, None, None)


async def spent_this_month(connection: AsyncConnection, now: datetime) -> int:
    return await _spent(connection, spend_day(now).replace(day=1), None)


async def ensure_budget(connection: AsyncConnection, budget_usd: float, now: datetime) -> None:
    """Refuses before any model call once today's slice is used."""
    if (await budget_today(connection, budget_usd, now)).is_used_up:
        raise RefusedError(RefusalReason.BUDGET_EXHAUSTED)


async def add_spend(connection: AsyncConnection, now: datetime, microusd: int) -> None:
    if microusd <= 0:
        return
    statement = insert(model_spend).values(day=spend_day(now), spent_microusd=microusd)
    await connection.execute(
        statement.on_conflict_do_update(
            index_elements=[model_spend.c.day],
            set_={
                "spent_microusd": model_spend.c.spent_microusd + statement.excluded.spent_microusd
            },
        )
    )
