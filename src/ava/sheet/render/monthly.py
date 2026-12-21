"""The Per bulan tab's requests (sheet 2.1, section 2): one block per currency, home first,
each with a row per month of the window, newest first: spending, income and the difference.

The figures are formulas over the Catatan tab, so they can't disagree with its rows, and a
filter there hides nothing here. No formula holds a word: the type and the currency point at
hidden cells in column G (the types at the top, each block's currency on its heading row),
and a month is a date cell. Formulas use the locale's separator and name the Catatan tab,
whose title every write puts back.

No merged cells: a merge outlives a clear, and one left by an earlier, differently shaped
write would make Google refuse the whole batch. The heading's words run over the empty cells
beside them instead.
"""

from dataclasses import dataclass
from datetime import date

from ava.holdings.asset_units import CURRENCY_SYMBOLS
from ava.metadata.vocabulary import EntryDirection
from ava.sheet.render.cells import (
    Cell,
    Formula,
    Request,
    area,
    background,
    borders,
    money_pattern,
    number_format,
    placed,
    repeat,
    size,
    text_look,
    write,
)
from ava.sheet.render.entry_words import EntryWords
from ava.sheet.render.page import top_requests, updated_line
from ava.sheet.render.palette import Palette
from ava.sheet.render.summary_blocks import a1, quoted_tab
from ava.sheet.render.view import EntriesView, SheetView
from ava.sheet.render.words import SheetWords

FIRST_ROW = 4  # 0-based: the first block's heading, under the title rows
LEFT = 1  # B: column A holds the logo
BLOCK_COLUMNS = 4  # month, spending, income, difference
HELPER = 6  # G, hidden: the type words and each block's currency
SPENDING_ROW, INCOME_ROW = 0, 1  # the type words' cells in column G
GAP_ROWS = 2  # between one block's last month and the next block's heading
WIDTH = HELPER + 1
LOGO_PIXELS = 100
MONTH_PIXELS = 110
VALUE_PIXELS = 140
HEADING_POINTS = 10
SUB_BAND_POINTS = 9
# The Catatan tab's columns the formulas read: date, type, amount, currency.
DAY_COLUMN, TYPE_COLUMN, AMOUNT_COLUMN, CURRENCY_COLUMN = "A", "E", "F", "G"


@dataclass(frozen=True)
class BlockLook:
    """What every block shares: the words, colours and how a formula is spelt here."""

    words: EntryWords
    palette: Palette
    separator: str
    catatan: str  # the Catatan tab's name, quoted for a formula


def _columns(first: int = 0, count: int = BLOCK_COLUMNS) -> tuple[int, int]:
    return LEFT + first, LEFT + first + count


def _sum(tab: str, separator: str, currency_cell: str, type_cell: str, month_cell: str) -> Formula:
    """One month's total of one type in one currency: dates from the month's first day up to
    the next month's."""

    def column(letter: str) -> str:
        return f"{tab}!${letter}:${letter}"

    criteria = [
        f"{column(CURRENCY_COLUMN)}{separator}{currency_cell}",
        f"{column(TYPE_COLUMN)}{separator}{type_cell}",
        f'{column(DAY_COLUMN)}{separator}">="&{month_cell}',
        f'{column(DAY_COLUMN)}{separator}"<"&EDATE({month_cell}{separator}1)',
    ]
    return Formula(f"=SUMIFS({column(AMOUNT_COLUMN)}{separator}{separator.join(criteria)})")


def _month_row(tab: str, separator: str, heading_row: int, row: int, month: date) -> list[Cell]:
    currency_cell = a1(HELPER, heading_row, fixed=True)
    month_cell = f"${a1(LEFT, row)}"
    spending = _sum(tab, separator, currency_cell, a1(HELPER, SPENDING_ROW, fixed=True), month_cell)
    income = _sum(tab, separator, currency_cell, a1(HELPER, INCOME_ROW, fixed=True), month_cell)
    difference = Formula(f"={a1(LEFT + 2, row)}-{a1(LEFT + 1, row)}")
    return [Cell(month), Cell(spending), Cell(income), Cell(difference)]


def _block(
    tab_id: int, heading_row: int, currency: str, entries: EntriesView, look: BlockLook
) -> list[Request]:
    words, palette = look.words, look.palette
    symbol = CURRENCY_SYMBOLS.get(currency, currency)
    header_row, first_month = heading_row + 1, heading_row + 2
    last_row = first_month + len(entries.months)
    month_rows = [
        _month_row(look.catatan, look.separator, heading_row, first_month + index, month)
        for index, month in enumerate(entries.months)
    ]
    heading = background(palette.brand) | text_look(
        palette.on_brand, points=HEADING_POINTS, bold=True
    )
    sub_band = background(palette.ledge) | text_look(
        palette.on_brand, points=SUB_BAND_POINTS, bold=True
    )
    values = background(palette.on_brand_muted) | text_look(palette.ink, bold=True)
    month_look = number_format(words.month_pattern, is_date=True)
    return [
        write(tab_id, heading_row, LEFT, [[Cell(words.per_month.format(symbol=symbol))]]),
        write(tab_id, heading_row, HELPER, [[Cell(currency)]]),
        repeat(area(tab_id, (heading_row, header_row), _columns()), heading | placed()),
        write(tab_id, header_row, LEFT, [[Cell(header) for header in words.month_headers]]),
        repeat(
            area(tab_id, (header_row, first_month), _columns()), sub_band | placed(centred=True)
        ),
        write(tab_id, first_month, LEFT, month_rows),
        repeat(
            area(tab_id, (first_month, last_row), _columns(0, 1)),
            background(palette.card) | text_look(palette.ink) | placed() | month_look,
        ),
        repeat(
            area(tab_id, (first_month, last_row), _columns(1, 3)),
            values | placed() | number_format(money_pattern(currency)),
        ),
        borders(area(tab_id, (heading_row, last_row), _columns()), palette.line),
    ]


def _helper_cells(tab_id: int, words: EntryWords) -> list[Request]:
    types = [
        [Cell(words.directions[EntryDirection.SPENDING])],
        [Cell(words.directions[EntryDirection.INCOME])],
    ]
    return [
        write(tab_id, SPENDING_ROW, HELPER, types),
        size(tab_id, "COLUMNS", HELPER, VALUE_PIXELS, hidden=True),
    ]


def _widths(tab_id: int) -> list[Request]:
    pixels = [LOGO_PIXELS, MONTH_PIXELS] + [VALUE_PIXELS] * (BLOCK_COLUMNS - 1)
    return [size(tab_id, "COLUMNS", column, width) for column, width in enumerate(pixels)]


def monthly_requests(
    view: SheetView,
    entries: EntriesView,
    sheet_words: SheetWords,
    palette: Palette,
    words: EntryWords,
) -> list[Request]:
    """Everything the Per bulan tab shows, written into a tab cleared just before."""
    tab_id = entries.monthly_tab_id
    catatan = view.tab_title(words.entries_tab)
    note = words.monthly_note.format(tab=catatan)
    lines = (words.monthly_tab, updated_line(view, sheet_words), note)
    requests = top_requests(tab_id, palette, WIDTH, lines)
    requests += _helper_cells(tab_id, words)
    look = BlockLook(words, palette, sheet_words.separator, quoted_tab(catatan))
    heading_row = FIRST_ROW
    for currency in entries.currencies:
        requests += _block(tab_id, heading_row, currency, entries, look)
        heading_row += 2 + len(entries.months) + GAP_ROWS
    return requests + _widths(tab_id)
