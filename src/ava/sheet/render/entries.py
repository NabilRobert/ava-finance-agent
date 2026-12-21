"""The Catatan tab's requests (sheet 2.1, section 2): the top, the header band, one row per
entry, newest first, and their looks.

The look is Aset & Hutang's: a dark header band frozen with the date column, with a filter;
banded rows with the Jumlah column tinted. Income amounts are in the brand colour and
spending in the accent's text colour, set cell by cell so they follow a row when the person
sorts. Each amount is in its own currency (D39), so a row's number pattern is its own.
"""

from decimal import Decimal

from ava.holdings.asset_units import CURRENCY_DIGITS
from ava.metadata.vocabulary import EntryDirection
from ava.sheet.render.cells import (
    Cell,
    Request,
    area,
    background,
    borders,
    money_pattern,
    number_format,
    placed,
    repeat,
    row_height,
    size,
    text_colours,
    text_look,
    write,
)
from ava.sheet.render.entry_words import EntryWords
from ava.sheet.render.holding_rows import FIRST_ROW, HEADER_ROW, column_pixels
from ava.sheet.render.page import top_requests, updated_line
from ava.sheet.render.palette import Palette
from ava.sheet.render.view import EntriesView, EntryRow, SheetView
from ava.sheet.render.words import SheetWords

COLUMN_COUNT = 9  # A to I
(DAY, TIME, NAME, CATEGORY, TYPE, AMOUNT,
 CURRENCY, RECEIPT, SOURCE) = range(COLUMN_COUNT)  # fmt: skip
WRAPPED_COLUMNS = (NAME, CATEGORY)
TIME_PATTERN = "hh:mm"
HEADER_POINTS = 9
HEADER_ROW_POINTS = 24
ALL_COLUMNS = (0, COLUMN_COUNT)


def amount_of(row: EntryRow) -> Decimal:
    """Minor units to the currency's own: rupiah and yen have none, a dollar two."""
    return Decimal(row.amount_minor).scaleb(-CURRENCY_DIGITS[row.currency])


def entry_cells(row: EntryRow, words: EntryWords) -> list[Cell]:
    """Every value typed: a name like `=IMPORTXML(...)` stays text (design, section 2)."""
    return [
        Cell(row.occurred_on),
        Cell(row.occurred_time),
        Cell(row.name),
        Cell(row.category),
        Cell(words.directions[row.direction]),
        Cell(amount_of(row), money_pattern(row.currency)),
        Cell(row.currency),
        Cell(words.receipt_mark if row.has_receipt else None),
        Cell(None if row.source is None else words.sources[row.source]),
    ]


def _column(tab_id: int, rows: tuple[int, int], column: int) -> dict[str, int]:
    return area(tab_id, rows, (column, column + 1))


def _header(tab_id: int, words: EntryWords, palette: Palette) -> list[Request]:
    band = background(palette.brand) | text_look(palette.on_brand, points=HEADER_POINTS, bold=True)
    return [
        row_height(tab_id, HEADER_ROW, HEADER_ROW_POINTS),
        write(tab_id, HEADER_ROW, 0, [[Cell(header) for header in words.headers]]),
        repeat(
            area(tab_id, (HEADER_ROW, HEADER_ROW + 1), ALL_COLUMNS), band | placed(centred=True)
        ),
    ]


def _looks(
    tab_id: int, span: tuple[int, int], sheet_words: SheetWords, palette: Palette
) -> list[Request]:
    """The card colour and body text, banded rows, free text wrapping, the Jumlah column
    tinted, and the date and time formats every row shares."""
    body = background(palette.card) | text_look(palette.ink) | placed()
    requests = [repeat(area(tab_id, span, ALL_COLUMNS), body)]
    for row in range(span[0] + 1, span[1], 2):
        requests.append(repeat(area(tab_id, (row, row + 1), ALL_COLUMNS), background(palette.sunk)))
    requests += [
        repeat(_column(tab_id, span, column), {"wrapStrategy": "WRAP"})
        for column in WRAPPED_COLUMNS
    ]
    tint = background(palette.on_brand_muted) | {"textFormat": {"bold": True}}
    requests.append(repeat(_column(tab_id, span, AMOUNT), tint))
    day = number_format(sheet_words.date_pattern, is_date=True)
    requests.append(repeat(_column(tab_id, span, DAY), day))
    requests.append(repeat(_column(tab_id, span, TIME), number_format(TIME_PATTERN, is_date=True)))
    return requests


def _amount_colours(entries: EntriesView, palette: Palette) -> Request:
    colours = [
        palette.brand if row.direction == EntryDirection.INCOME else palette.link
        for row in entries.rows
    ]
    return text_colours(entries.entries_tab_id, FIRST_ROW, AMOUNT, colours)


def _tools(tab_id: int, last_row: int, widths: list[int]) -> list[Request]:
    """The filter over the header and rows, and each column's width."""
    span = area(tab_id, (HEADER_ROW, last_row), ALL_COLUMNS)
    requests: list[Request] = [{"setBasicFilter": {"filter": {"range": span}}}]
    requests += [size(tab_id, "COLUMNS", column, pixels) for column, pixels in enumerate(widths)]
    return requests


def entries_requests(
    view: SheetView,
    entries: EntriesView,
    sheet_words: SheetWords,
    palette: Palette,
    words: EntryWords,
) -> list[Request]:
    """Everything the Catatan tab shows, written into a tab cleared just before."""
    tab_id = entries.entries_tab_id
    note = words.entries_note.format(year=entries.since.year)  # the window's first year
    lines = (words.entries_tab, updated_line(view, sheet_words), note)
    requests = top_requests(tab_id, palette, COLUMN_COUNT, lines)
    requests += _header(tab_id, words, palette)
    rows = [entry_cells(row, words) for row in entries.rows]
    last_row = FIRST_ROW + len(rows)
    if rows:
        span = (FIRST_ROW, last_row)
        requests.append(write(tab_id, FIRST_ROW, 0, rows))
        requests += _looks(tab_id, span, sheet_words, palette)
        requests.append(_amount_colours(entries, palette))
        requests.append(borders(area(tab_id, span, ALL_COLUMNS), palette.line))
    widths = column_pixels(list(words.headers), rows, {})
    return requests + _tools(tab_id, last_row, widths)
