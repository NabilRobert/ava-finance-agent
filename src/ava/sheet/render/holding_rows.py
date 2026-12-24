"""The "Aset & Hutang" tab's rows: one per holding, columns A to O (design, section 2).

Values come from the worth function's lines (D54), never worked out again, so a sum over
column G gives Yosan's own totals. A holding with no line today (closed, or not yet added)
has a blank value, and so does one with no price yet. The row key (P), the ✏️ marks and the
pending cells come with sheet edits (A6b). Q, hidden, holds each owned row's liquid group
word for the summary's formulas (D103). The tab's looks are in holdings.py.
"""

import re
import unicodedata
from datetime import date, time
from decimal import Decimal

from ava.holdings.asset_units import METAL_OF_KIND, METALS, whole_units
from ava.holdings.kind_names import FIXED_KIND_NAMES
from ava.holdings.worth import Holding, Line
from ava.metadata.vocabulary import HoldingKind, HoldingSide
from ava.sheet.render.cells import (
    Cell,
    currency_pattern,
    decimal_places,
    digits_pattern,
    money_pattern,
)
from ava.sheet.render.view import SheetView
from ava.sheet.render.words import SheetWords

HEADER_ROW = 3  # 0-based: rows 1 to 3 are the logo, the title and the update time
FIRST_ROW = HEADER_ROW + 1
COLUMN_COUNT = 15  # A to O
(KIND, NAME, DESCRIPTION, SIDE, AMOUNT, UNIT, VALUE, PRICE, PRICE_DAY, RATE,
 PURCHASE_PRICE, PURCHASE_DAY, ADDED, CLOSED, NOTE) = range(COLUMN_COUNT)  # fmt: skip
# Hidden, past A6b's row key (P): "LIKUID" or "NON-LIKUID" on each owned row, so the summary
# can split one kind between its two groups when its holdings answer differently (D103).
LIQUID_GROUP = 16  # Q
WRAPPED_COLUMNS = (KIND, NAME, DESCRIPTION, NOTE)  # free text wraps, its row grows
DATE_COLUMNS = (PRICE_DAY, PURCHASE_DAY, ADDED, CLOSED)
MAX_PRICE_PLACES = 6  # a yen home's rupiah rate is about 0.0094
MAX_GRAM_PLACES = 3  # amounts are kept in milligrams
BASIS_POINTS_PER_PERCENT = 100
BASIS_POINTS = 10_000
# Column widths in characters of the body font, as the preview sizes them: bold capitals
# run about a fifth wider; past the widest, an entry wraps.
CAPITALS_WIDTH = 1.2
COLUMN_PADDING = 3
MIN_COLUMN_CHARACTERS = 12
MAX_COLUMN_CHARACTERS = 40
PIXELS_PER_CHARACTER = 7  # Arial 10's average character, Google's import of the width unit
DATE_SAMPLE = "30 Des 2026"  # every date pattern shows about this many characters
TIME_SAMPLE = "23:59"
WIDE_CHARACTERS = ("W", "F")  # East Asian wide and full-width: two characters' room
KIND_ORDER = list(HoldingKind)


def kind_label(holding: Holding, language: str) -> str:
    """The kind's name in the sheet's language, or the person's own kind's name (D61)."""
    return holding.custom_kind_name or FIXED_KIND_NAMES[language][holding.kind]


def sort_key(holding: Holding) -> tuple[int, int, str, str]:
    """Owned first, then owed; each by kind, the person's own kinds after Lainnya, then name."""
    side = 0 if holding.side == HoldingSide.OWNED else 1
    custom = (holding.custom_kind_name or "").casefold()
    return side, KIND_ORDER.index(holding.kind), custom, holding.name.casefold()


def _amount_pattern(unit: str, amount: Decimal, home: str) -> str:
    """2.5 g; 2.500.000 in the home currency; USD 1,050.00 in any other."""
    if unit in METALS:
        return digits_pattern(min(decimal_places(amount), MAX_GRAM_PLACES)) + '" g"'
    if unit == home:
        return currency_pattern(unit)  # the Nilai header already names the home currency
    return f'"{unit} "' + currency_pattern(unit)


def _amount(holding: Holding, line: Line | None, home: str) -> Cell:
    """Today's amount; for a holding that no longer counts, its last one."""
    if line is None and not holding.amounts:
        return Cell(None)
    amount_minor = line.amount_minor if line else holding.amounts[-1][1]
    amount = whole_units(amount_minor, holding.unit)
    return Cell(amount, _amount_pattern(holding.unit, amount, home))


def _price(holding: Holding, line: Line | None) -> Cell:
    """The rate used for a currency; always blank for gold and silver (goldprice.dev's terms)."""
    if line is None or line.price is None or holding.kind in METAL_OF_KIND:
        return Cell(None)
    places = min(decimal_places(line.price.price), MAX_PRICE_PLACES)
    return Cell(line.price.price, digits_pattern(places))


def _rate(holding: Holding) -> Cell:
    if holding.yearly_rate_bps is None:
        return Cell(None)
    percent = Decimal(holding.yearly_rate_bps) / BASIS_POINTS_PER_PERCENT
    pattern = digits_pattern(decimal_places(percent)) + "%"
    return Cell(Decimal(holding.yearly_rate_bps) / BASIS_POINTS, pattern)


def _purchase_price(holding: Holding) -> Cell:
    if holding.purchase_price_minor is None or holding.purchase_currency is None:
        return Cell(None)
    price = whole_units(holding.purchase_price_minor, holding.purchase_currency)
    return Cell(price, money_pattern(holding.purchase_currency))


def note(line: Line | None, today: date, words: SheetWords) -> str | None:
    """Yosan's note: no price yet; an estimate and its rate; a price days old; or nothing."""
    if line is None:
        return None
    return "; ".join(notes(line, today, words)) or None


def notes(line: Line, today: date, words: SheetWords) -> list[str]:
    """The note's parts, in the words' language; Ask's holdings tool quotes them too."""
    if line.value is None:
        return [words.no_price]
    notes: list[str] = []
    if line.is_estimate and line.holding.yearly_rate_bps:
        percent = Decimal(line.holding.yearly_rate_bps) / BASIS_POINTS_PER_PERCENT
        rate = format(percent.normalize(), "+f").replace(".", words.decimal_mark)
        notes.append(words.estimate.format(rate=rate))
    if line.is_stale and line.price is not None:
        notes.append(words.stale.format(days=(today - line.price.fetched_at.date()).days))
    return notes


def holding_row(
    holding: Holding, line: Line | None, view: SheetView, words: SheetWords
) -> list[Cell]:
    """Columns A to O for one holding."""
    side = words.owned if holding.side == HoldingSide.OWNED else words.owed
    unit = words.gram if holding.unit in METALS else holding.unit
    price_day = line.price.fetched_at.date() if line and line.price else None
    return [
        Cell(kind_label(holding, view.language)),
        Cell(holding.name),
        Cell(holding.description or None),
        Cell(side),
        _amount(holding, line, view.home),
        Cell(unit),
        Cell(line.value if line else None),
        _price(holding, line),
        Cell(price_day),
        _rate(holding),
        _purchase_price(holding),
        Cell(holding.purchase_on),
        Cell(holding.added_on),
        Cell(holding.closed_on),
        Cell(note(line, view.worth.day, words)),
    ]


def holding_rows(view: SheetView, words: SheetWords) -> list[tuple[Holding, list[Cell]]]:
    """Every holding with its cells, in the tab's order."""
    lines = {line.holding.holding_id: line for line in view.worth.lines}
    ordered = sorted(view.holdings, key=sort_key)
    return [
        (holding, holding_row(holding, lines.get(holding.holding_id), view, words))
        for holding in ordered
    ]


def _display_width(text: str) -> int:
    return sum(2 if unicodedata.east_asian_width(c) in WIDE_CHARACTERS else 1 for c in text)


def _shown_width(cell: Cell, column_pattern: str | None) -> int:
    """About how many characters a cell shows, number formats included."""
    value = cell.value
    if value is None or isinstance(value, str):
        return _display_width(value or "")
    if isinstance(value, date):
        return len(DATE_SAMPLE)
    if isinstance(value, time):
        return len(TIME_SAMPLE)
    marks = "".join(re.findall(r'"([^"]*)"', cell.pattern or column_pattern or ""))
    return _display_width(marks) + len(f"{value:,}")


def column_pixels(
    headers: list[str], rows: list[list[Cell]], column_patterns: dict[int, str]
) -> list[int]:
    """As wide as its title or its longest entry, between the narrowest and the widest."""
    widths: list[int] = []
    for column, header in enumerate(headers):
        title = _display_width(header) * CAPITALS_WIDTH
        pattern = column_patterns.get(column)
        entry = max((_shown_width(row[column], pattern) for row in rows), default=0)
        characters = max(title, entry) + COLUMN_PADDING
        characters = min(max(characters, MIN_COLUMN_CHARACTERS), MAX_COLUMN_CHARACTERS)
        widths.append(round(characters * PIXELS_PER_CHARACTER))
    return widths
