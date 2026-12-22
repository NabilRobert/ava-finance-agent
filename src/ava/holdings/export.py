"""A person's holdings in their export (D57, rule 7): two CSV files beside the entries.

- `aset.csv`: one row per holding, as stored (kind, side, unit, when added or closed, what
  was paid, the yearly rate), the name of its custom kind (D61) and its description (A6),
  each empty for none.
- `aset-riwayat.csv`: one row per dated amount, with its value in the home currency on that
  day and the price that value used: when the price was fetched and from where. The values
  come from the worth function (src/ava/holdings/worth.py), so the export and /aset never disagree.

Holdings are exported whether assets are switched on or off: they are the person's data
either way. A business has no holdings, so its export has neither file.
"""

import csv
import io
import uuid
from decimal import Decimal
from typing import Final

from sqlalchemy.ext.asyncio import AsyncConnection

from ava.holdings.asset_units import whole_units
from ava.holdings.worth import Holding, Line, PriceBook, worth_on
from ava.holdings.worth_store import load_holdings, load_price_book
from ava.parsing.amount import Currency
from ava.request.owners import home_currency_of
from ava.spreadsheet_text import safe_for_spreadsheets

HOLDINGS_FILE: Final = "aset.csv"
HISTORY_FILE: Final = "aset-riwayat.csv"
HOLDINGS_HEADER: Final = (
    "holding_id",
    "name",
    "kind",
    "side",
    "unit",
    "added_on",
    "closed_on",
    "purchase_price",
    "purchase_currency",
    "purchase_on",
    "yearly_rate_percent",
    "custom_kind",
    "description",
)
# amount is in the holding's own unit (grams for a metal); value in the home currency, empty
# with no price yet. price is per whole unit (per gram for a metal), empty when none was
# needed (a holding in the home currency).
HISTORY_HEADER: Final = (
    "holding_id",
    "name",
    "on_day",
    "amount",
    "unit",
    "value",
    "home_currency",
    "price",
    "price_fetched_at",
    "price_source",
    "is_estimate",
)
BASIS_POINTS_PER_PERCENT = 100


def _text(value: object) -> str:
    return "" if value is None else str(value)


def _plain(number: Decimal) -> str:
    """A stored number as people write it: 1500000 for 1500000.000000000000, never 1.5E+6."""
    return f"{number.normalize():f}"


def _paid(holding: Holding) -> str:
    """What was paid, in whole units of its currency; empty when not given."""
    if holding.purchase_price_minor is None or holding.purchase_currency is None:
        return ""
    return _plain(whole_units(holding.purchase_price_minor, holding.purchase_currency))


def _holding_row(holding: Holding) -> tuple[str, ...]:
    rate = holding.yearly_rate_bps
    return (
        str(holding.holding_id),
        safe_for_spreadsheets(holding.name),
        holding.kind.value,
        holding.side.value,
        holding.unit,
        holding.added_on.isoformat(),
        _text(holding.closed_on),
        _paid(holding),
        _text(holding.purchase_currency),
        _text(holding.purchase_on),
        "" if rate is None else _plain(Decimal(rate) / BASIS_POINTS_PER_PERCENT),
        safe_for_spreadsheets(holding.custom_kind_name or ""),
        safe_for_spreadsheets(holding.description or ""),
    )


def _history_row(line: Line, on_day: str, home: str) -> tuple[str, ...]:
    holding, price = line.holding, line.price
    return (
        str(holding.holding_id),
        safe_for_spreadsheets(holding.name),
        on_day,
        _plain(whole_units(line.amount_minor, holding.unit)),
        holding.unit,
        _text(line.value),
        home,
        "" if price is None else _plain(price.price),
        "" if price is None else price.fetched_at.isoformat(timespec="minutes"),
        "" if price is None else price.source,
        "yes" if line.is_estimate else "no",
    )


def _history_rows(holding: Holding, book: PriceBook, home: str) -> list[tuple[str, ...]]:
    """Each dated amount, valued on its own day, as /aset would have shown it then."""
    rows: list[tuple[str, ...]] = []
    for on_day in sorted({day for day, _amount in holding.amounts}):  # a day's latest amount
        lines = worth_on([holding], book, home, on_day).lines
        rows.extend(_history_row(line, on_day.isoformat(), home) for line in lines)
    return rows


def _csv(header: tuple[str, ...], rows: list[tuple[str, ...]]) -> str:
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(header)
    writer.writerows(rows)
    return output.getvalue()


async def holdings_files(connection: AsyncConnection, user_id: uuid.UUID) -> dict[str, str]:
    """The two files by name, or none for someone with no holdings. The caller scopes the
    connection to the person (row-level security)."""
    owned = await load_holdings(connection, user_id)
    if not owned:
        return {}
    home = (await home_currency_of(connection, user_id) or Currency.IDR).value
    book = await load_price_book(connection, {holding.unit for holding in owned}, home)
    history = [row for holding in owned for row in _history_rows(holding, book, home)]
    return {
        HOLDINGS_FILE: _csv(HOLDINGS_HEADER, [_holding_row(holding) for holding in owned]),
        HISTORY_FILE: _csv(HISTORY_HEADER, history),
    }
