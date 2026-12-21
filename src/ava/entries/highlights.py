"""Wawasan's highlights for a range of days, beside the totals in entries/totals.py: how many
entries there are and how many still have no category, the biggest ones, and money per
weekday. All in SQL, so a year of entries never reaches the browser to be counted, and
per currency, never mixed (D39). Only the owner's entries (entries.py: owned_by).
"""

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.content.tables import ledger_entries
from ava.entries.search import ENTRY_COLUMNS, owned_by
from ava.entries.totals import DayRange, in_range
from ava.metadata.records import Owner

BIGGEST_SHOWN = 5  # the biggest entries Wawasan lists, per direction and currency


async def entry_counts(
    connection: AsyncConnection, owner: Owner, days: DayRange
) -> list[dict[str, object]]:
    """How many entries per direction and currency, and how many of them have no category."""
    has_no_category = ledger_entries.c.category.is_(None)
    result = await connection.execute(
        select(
            ledger_entries.c.direction,
            ledger_entries.c.currency,
            func.count(),
            func.count().filter(has_no_category),
        )
        .where(owned_by(owner), *in_range(days))
        .group_by(ledger_entries.c.direction, ledger_entries.c.currency)
    )
    return [
        {
            "direction": str(direction),
            "currency": currency,
            "entries": int(entries),
            "uncategorised": int(uncategorised),
        }
        for direction, currency, entries, uncategorised in result.all()
    ]


async def biggest_entries(
    connection: AsyncConnection, owner: Owner, days: DayRange
) -> list[dict[str, object]]:
    """The BIGGEST_SHOWN largest entries per direction and currency, largest first. The id
    breaks ties, so two equal amounts always come back in the same order."""
    rank = (
        func.row_number()
        .over(
            partition_by=(ledger_entries.c.direction, ledger_entries.c.currency),
            order_by=(ledger_entries.c.amount_minor.desc(), ledger_entries.c.entry_id),
        )
        .label("rank")
    )
    ranked = select(*ENTRY_COLUMNS, rank).where(owned_by(owner), *in_range(days)).subquery()
    listing = (
        select(*(column for column in ranked.c if column.name != "rank"))
        .where(ranked.c.rank <= BIGGEST_SHOWN)
        .order_by(ranked.c.amount_minor.desc(), ranked.c.entry_id)
    )
    rows = (await connection.execute(listing)).mappings().all()
    return [{**row, "entry_id": str(row["entry_id"])} for row in rows]


async def weekday_totals(
    connection: AsyncConnection, owner: Owner, days: DayRange
) -> list[dict[str, object]]:
    """Sums per weekday (1 is Monday, 7 is Sunday, as ISO counts), direction and currency."""
    weekday = func.extract("isodow", ledger_entries.c.occurred_on).label("weekday")
    result = await connection.execute(
        select(
            weekday,
            ledger_entries.c.direction,
            ledger_entries.c.currency,
            func.sum(ledger_entries.c.amount_minor),
        )
        # An infinite day (0001-01-01, stored before entry days were bounded) has no weekday.
        .where(owned_by(owner), *in_range(days), func.isfinite(ledger_entries.c.occurred_on))
        .group_by(weekday, ledger_entries.c.direction, ledger_entries.c.currency)
        .order_by(weekday)
    )
    return [
        {
            "weekday": int(day),
            "direction": str(direction),
            "currency": currency,
            "total_minor": int(total),
        }
        for day, direction, currency, total in result.all()
    ]
