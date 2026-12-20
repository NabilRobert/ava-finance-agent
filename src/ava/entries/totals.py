"""Money summed over any range of days, for Wawasan's range filters (D33 addendum, Wawasan
ranges): per day, month or year, and per category, in SQL, so a year of entries is never
sent to the browser to be added up. Only the owner's entries (entries.py: owned_by), and
never across currencies: rupiah and yen are summed apart (D39).
"""

from dataclasses import dataclass
from datetime import date
from enum import StrEnum

from sqlalchemy import ColumnElement, func, select
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.content.tables import ledger_entries
from ava.entries.search import owned_by
from ava.metadata.records import Owner


class Grain(StrEnum):
    """What one bar on the chart counts."""

    DAY = "day"
    MONTH = "month"
    YEAR = "year"


# How each grain's period is written: "2026-12-08", "2026-12", "2026".
PERIOD_FORMAT = {Grain.DAY: "%Y-%m-%d", Grain.MONTH: "%Y-%m", Grain.YEAR: "%Y"}


@dataclass(frozen=True)
class DayRange:
    """From one day to another, both included."""

    first: date
    last: date


def in_range(days: DayRange) -> tuple[ColumnElement[bool], ColumnElement[bool]]:
    return (
        ledger_entries.c.occurred_on >= days.first,
        ledger_entries.c.occurred_on <= days.last,
    )


async def period_totals(
    connection: AsyncConnection, owner: Owner, days: DayRange, grain: Grain
) -> list[dict[str, object]]:
    """Sums per period, direction and currency inside the range."""
    period = func.date_trunc(grain.value, ledger_entries.c.occurred_on).label("period")
    result = await connection.execute(
        select(
            period,
            ledger_entries.c.direction,
            ledger_entries.c.currency,
            func.sum(ledger_entries.c.amount_minor),
        )
        .where(owned_by(owner), *in_range(days))
        .group_by(period, ledger_entries.c.direction, ledger_entries.c.currency)
        .order_by(period, ledger_entries.c.direction, ledger_entries.c.currency)
    )
    return [
        {
            "period": start.strftime(PERIOD_FORMAT[grain]),
            "direction": str(direction),
            "currency": currency,
            "total_minor": int(total),
        }
        for start, direction, currency, total in result.all()
    ]


async def category_totals(
    connection: AsyncConnection, owner: Owner, days: DayRange
) -> list[dict[str, object]]:
    """Sums per category, direction and currency inside the range; no category is null."""
    result = await connection.execute(
        select(
            ledger_entries.c.category,
            ledger_entries.c.direction,
            ledger_entries.c.currency,
            func.sum(ledger_entries.c.amount_minor),
        )
        .where(owned_by(owner), *in_range(days))
        .group_by(ledger_entries.c.category, ledger_entries.c.direction, ledger_entries.c.currency)
    )
    return [
        {
            "category": category,
            "direction": str(direction),
            "currency": currency,
            "total_minor": int(total),
        }
        for category, direction, currency, total in result.all()
    ]


async def first_entry_day(connection: AsyncConnection, owner: Owner) -> date | None:
    """The day of the owner's oldest entry, where "all time" starts."""
    return await connection.scalar(
        select(func.min(ledger_entries.c.occurred_on)).where(owned_by(owner))
    )
