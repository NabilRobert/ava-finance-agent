"""The "Aset & Hutang" tab's requests: the top, the header band, the rows and their looks.

The look is the preview's (docs/planning/sheet-preview/make_sheet_preview.py): a dark header
band frozen with the first two columns, with a filter; banded rows with the Nilai column
tinted; the owed side in the accent; a closed holding grey and italic. Every look is set per
range, in an order where a later range wins over an earlier one.
"""

from ava.holdings.asset_units import CURRENCY_SYMBOLS
from ava.holdings.worth import Holding, is_liquid
from ava.metadata.vocabulary import HoldingSide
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
    text_look,
    write,
)
from ava.sheet.render.holding_rows import (
    COLUMN_COUNT,
    DATE_COLUMNS,
    FIRST_ROW,
    HEADER_ROW,
    LIQUID_GROUP,
    PIXELS_PER_CHARACTER,
    SIDE,
    VALUE,
    WRAPPED_COLUMNS,
    column_pixels,
    holding_rows,
)
from ava.sheet.render.page import top_requests, updated_line
from ava.sheet.render.palette import Palette, colour
from ava.sheet.render.view import SheetView
from ava.sheet.render.words import SheetWords

HEADER_POINTS = 9
HEADER_ROW_POINTS = 24  # one line of titles: the columns are sized to fit them
ALL_COLUMNS = (0, COLUMN_COUNT)


def _header_requests(tab_id: int, headers: list[str], palette: Palette) -> list[Request]:
    band = background(palette.brand) | text_look(palette.on_brand, points=HEADER_POINTS, bold=True)
    return [
        row_height(tab_id, HEADER_ROW, HEADER_ROW_POINTS),
        write(tab_id, HEADER_ROW, 0, [[Cell(header) for header in headers]]),
        repeat(
            area(tab_id, (HEADER_ROW, HEADER_ROW + 1), ALL_COLUMNS), band | placed(centred=True)
        ),
    ]


def _column(tab_id: int, rows: tuple[int, int], column: int) -> dict[str, int]:
    return area(tab_id, rows, (column, column + 1))


def _base_looks(tab_id: int, rows: tuple[int, int], palette: Palette, home: str) -> list[Request]:
    """The card colour and body text on every row; free text wraps; the Nilai column tinted;
    the number formats every row shares."""
    body = background(palette.card) | text_look(palette.ink) | placed()
    requests = [repeat(area(tab_id, rows, ALL_COLUMNS), body)]
    requests += [
        repeat(_column(tab_id, rows, column), {"wrapStrategy": "WRAP"})
        for column in WRAPPED_COLUMNS
    ]
    for row in range(rows[0] + 1, rows[1], 2):
        requests.append(repeat(area(tab_id, (row, row + 1), ALL_COLUMNS), background(palette.sunk)))
    tint = background(palette.on_brand_muted) | {"textFormat": {"bold": True}}
    requests.append(repeat(_column(tab_id, rows, VALUE), tint | number_format(money_pattern(home))))
    return requests


def _date_looks(tab_id: int, rows: tuple[int, int], words: SheetWords) -> list[Request]:
    day = number_format(words.date_pattern, is_date=True)
    return [repeat(_column(tab_id, rows, column), day) for column in DATE_COLUMNS]


def _state_looks(tab_id: int, holdings: list[Holding], palette: Palette) -> list[Request]:
    """The owed side in the accent; a closed holding greyed and italic, over everything."""
    requests: list[Request] = []
    owed = [
        FIRST_ROW + index
        for index, holding in enumerate(holdings)
        if holding.side == HoldingSide.OWED
    ]
    if owed:  # owed rows come last, so they are one range
        accent = {"textFormat": {"bold": True, "foregroundColorStyle": colour(palette.link)}}
        requests.append(repeat(_column(tab_id, (owed[0], owed[-1] + 1), SIDE), accent))
    closed = {"textFormat": {"italic": True, "foregroundColorStyle": colour(palette.muted)}}
    for index, holding in enumerate(holdings):
        if holding.closed_on is not None:
            row = FIRST_ROW + index
            requests.append(repeat(area(tab_id, (row, row + 1), ALL_COLUMNS), closed))
    return requests


def _liquid_groups(
    tab_id: int, holdings: list[Holding], words: SheetWords, palette: Palette
) -> list[Request]:
    """Column Q, hidden: each owned row's group word, which the summary's kind rows match;
    blank for what is owed. Its own write, so A6b's row key in P is never touched."""
    cells: list[list[Cell]] = []
    for holding in holdings:
        if holding.side == HoldingSide.OWED:
            cells.append([Cell(None)])
        else:
            cells.append([Cell(words.liquid if is_liquid(holding) else words.non_liquid)])
    rows = (FIRST_ROW, FIRST_ROW + len(holdings))
    return [
        write(tab_id, FIRST_ROW, LIQUID_GROUP, cells),
        repeat(_column(tab_id, rows, LIQUID_GROUP), text_look(palette.ink)),
        size(tab_id, "COLUMNS", LIQUID_GROUP, PIXELS_PER_CHARACTER, hidden=True),
    ]


def _sheet_tools(tab_id: int, last_row: int, widths: list[int]) -> list[Request]:
    """The filter over the header and rows, each column's width, and rows grown to fit."""
    requests: list[Request] = [
        {"setBasicFilter": {"filter": {"range": area(tab_id, (HEADER_ROW, last_row), ALL_COLUMNS)}}}
    ]
    requests += [size(tab_id, "COLUMNS", column, pixels) for column, pixels in enumerate(widths)]
    if last_row > FIRST_ROW:
        span = {
            "sheetId": tab_id,
            "dimension": "ROWS",
            "startIndex": FIRST_ROW,
            "endIndex": last_row,
        }
        requests.append({"autoResizeDimensions": {"dimensions": span}})
    return requests


def holdings_requests(view: SheetView, words: SheetWords, palette: Palette) -> list[Request]:
    """Everything the tab shows, written into a tab cleared just before."""
    tab_id = view.holdings_tab_id
    symbol = CURRENCY_SYMBOLS[view.home]
    headers = [header.format(symbol=symbol) for header in words.headers]
    placed_rows = holding_rows(view, words)
    holdings = [holding for holding, _ in placed_rows]
    rows = [cells for _, cells in placed_rows]
    last_row = FIRST_ROW + len(rows)
    lines = (words.holdings_tab, updated_line(view, words))
    requests = top_requests(tab_id, palette, COLUMN_COUNT, lines)
    requests += _header_requests(tab_id, headers, palette)
    if rows:
        span = (FIRST_ROW, last_row)
        requests.append(write(tab_id, FIRST_ROW, 0, rows))
        requests += _base_looks(tab_id, span, palette, view.home)
        requests += _date_looks(tab_id, span, words)
        requests += _state_looks(tab_id, holdings, palette)
        requests.append(borders(area(tab_id, span, ALL_COLUMNS), palette.line))
        requests += _liquid_groups(tab_id, holdings, words, palette)
    widths = column_pixels(headers, rows, {VALUE: money_pattern(view.home)})
    return requests + _sheet_tools(tab_id, last_row, widths)
