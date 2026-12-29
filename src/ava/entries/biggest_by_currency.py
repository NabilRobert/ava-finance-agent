"""The biggest entries of each currency, never ranked against each other (bug 212).

Rupiah and yen are both whole units, so ¥900 is a smaller number than Rp250.000 but not less
money: their amounts can't be ranked together. The search (search.py) already ranks within
each currency and takes the ranks in turn; this asks it for enough rows to hold each
currency's own biggest few and lists one currency after the other. The recipe answers
(ask/recipes/run.py) and D125's plain answers (ask/plain_answer.py) both use it.
"""

from dataclasses import replace

from sqlalchemy.ext.asyncio import AsyncConnection

from ava.entries.search import EntryQuery, EntrySearch, find_entries
from ava.metadata.records import Owner


async def find_biggest_in_each_currency(
    connection: AsyncConnection, owner: Owner, query: EntryQuery, count: int
) -> EntrySearch:
    """The `count` biggest of each currency found, one currency after another; with one
    currency, simply its `count` biggest. `query` must ask for the biggest first."""
    found = await find_entries(connection, owner, query, limit=count)
    if len(found.currencies) < 2:
        return found
    every_currency = await find_entries(
        connection, owner, query, limit=count * len(found.currencies)
    )
    rows_by_currency: dict[str, list[dict[str, object]]] = {}
    for row in every_currency.rows:
        rows_by_currency.setdefault(str(row["currency"]), []).append(row)
    rows: list[dict[str, object]] = []
    for currency_rows in rows_by_currency.values():
        rows.extend(currency_rows[:count])
    return replace(every_currency, rows=rows)
