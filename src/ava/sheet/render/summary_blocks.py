"""The Ringkasan tab's two statement blocks, ASET and UTANG: a heading band, sub-bands, one
row per kind, and a total (design, section 2; the preview's preview_summary.py).

Every figure is a formula over the "Aset & Hutang" tab, in the locale's argument separator.
No formula holds a word: a kind's total points at the row's own Jenis cell and at hidden
cells holding the side's word and, under ASET, the group's word (matched against the
holdings' hidden column Q, D103), so a sheet in any language sums the same way.
"""

from dataclasses import dataclass

from ava.sheet.render.cells import (
    Cell,
    Formula,
    Request,
    Value,
    area,
    background,
    borders,
    number_format,
    placed,
    repeat,
    text_look,
    write,
)
from ava.sheet.render.holding_rows import FIRST_ROW as HOLDINGS_FIRST_ROW
from ava.sheet.render.holding_rows import LIQUID_GROUP
from ava.sheet.render.palette import Palette
from ava.sheet.render.words import SheetWords

FIRST_ROW = 4  # 0-based: the blocks' heading row, under the title rows
BLOCK_COLUMNS = 3  # Jenis, Nilai, Porsi
SHARE_PATTERN = "0.0%"
SUB_BAND_POINTS = 9


@dataclass(frozen=True)
class Sheet:
    """What every block needs: where it writes, and how a formula is spelt there."""

    tab_id: int
    separator: str
    holdings_tab: str  # quoted for a formula: 'Aset & Hutang'
    money: str  # the home currency's number pattern
    symbol: str  # the home currency's symbol, for the Nilai heading
    palette: Palette


@dataclass(frozen=True)
class Group:
    label: str | None  # the sub-band's word, or none
    kinds: list[str]
    # The hidden cell holding the group's word, as $I$7, matched against the holdings'
    # column Q; None for a group of every row of the side (UTANG).
    group_cell: str | None = None


@dataclass(frozen=True)
class Block:
    left: int
    title: str
    band: str  # the heading band's colour
    on_band: str
    side_cell: str  # the hidden cell holding the side's word, as $I$5
    groups: list[Group]


@dataclass(frozen=True)
class PlacedBlock:
    requests: list[Request]
    total_row: int
    spans: list[tuple[int, int]]  # each group's first row (its sub-band) and last row


def a1(column: int, row: int, *, fixed: bool = False) -> str:
    letter = chr(ord("A") + column)
    return f"${letter}${row + 1}" if fixed else f"{letter}{row + 1}"


def quoted_tab(name: str) -> str:
    return "'" + name.replace("'", "''") + "'"


def _columns(block: Block, first: int = 0, count: int = BLOCK_COLUMNS) -> tuple[int, int]:
    return block.left + first, block.left + first + count


def _sub_band(sheet: Sheet, block: Block, row: int, label: str) -> list[Request]:
    look = background(sheet.palette.on_brand_muted) | text_look(
        sheet.palette.ink, points=SUB_BAND_POINTS, bold=True
    )
    return [
        write(sheet.tab_id, row, block.left, [[Cell(label)]]),
        repeat(area(sheet.tab_id, (row, row + 1), _columns(block)), look),
    ]


def _kind_row(
    sheet: Sheet, block: Block, group: Group, kind: str, rows: tuple[int, int]
) -> list[Request]:
    """Jenis; Nilai as column G summed where kind, side and (under ASET) group match exactly;
    Porsi of the block's total. SUMPRODUCT's `=` reads no wildcards or comparisons, which
    SUMIFS would find in a kind named "Saham*" or ">5". `rows`: this row, the total's row."""
    row, total_row = rows
    tab, separator = sheet.holdings_tab, sheet.separator
    kind_cell, value_cell = a1(block.left, row), a1(block.left + 1, row)
    total_cell = a1(block.left + 1, total_row, fixed=True)
    first = HOLDINGS_FIRST_ROW + 1  # from the first holding's row down, the header left out
    kinds, sides = f"{tab}!A{first}:A={kind_cell}", f"{tab}!D{first}:D={block.side_cell}"
    matches = f"({kinds})*({sides})"
    if group.group_cell is not None:
        column = chr(ord("A") + LIQUID_GROUP)
        matches += f"*({tab}!{column}{first}:{column}={group.group_cell})"
    sums = f"=SUMPRODUCT({matches}*{tab}!G{first}:G)"
    share = f"=IFERROR({value_cell}/{total_cell}{separator}0)"
    cells = [Cell(kind), Cell(Formula(sums)), Cell(Formula(share))]
    stripe = sheet.palette.sunk if row % 2 else sheet.palette.card
    figures = area(sheet.tab_id, (row, row + 1), _columns(block, first=1, count=2))
    return [write(sheet.tab_id, row, block.left, [cells]), repeat(figures, background(stripe))]


def _body(
    sheet: Sheet, block: Block, total_row: int
) -> tuple[list[Request], list[tuple[int, int]]]:
    requests: list[Request] = []
    spans: list[tuple[int, int]] = []
    row = FIRST_ROW + 1
    for group in block.groups:
        first = row
        if group.label is not None:
            requests += _sub_band(sheet, block, row, group.label)
            row += 1
        for kind in group.kinds:
            requests += _kind_row(sheet, block, group, kind, (row, total_row))
            row += 1
        spans.append((first, row - 1))
    return requests, spans


def _body_looks(sheet: Sheet, block: Block, rows: tuple[int, int]) -> list[Request]:
    """Body text, kind names that wrap, the grid, and the money and share formats."""
    tab_id = sheet.tab_id
    return [
        repeat(area(tab_id, rows, _columns(block)), text_look(sheet.palette.ink) | placed()),
        repeat(area(tab_id, rows, _columns(block, count=1)), {"wrapStrategy": "WRAP"}),
        borders(area(tab_id, rows, _columns(block)), sheet.palette.line),
        repeat(area(tab_id, rows, _columns(block, 1, 1)), number_format(sheet.money)),
        repeat(area(tab_id, rows, _columns(block, 2, 1)), number_format(SHARE_PATTERN)),
    ]


def _total(sheet: Sheet, block: Block, total_row: int, words: SheetWords) -> list[Request]:
    """The total band: the SUM of the kind rows above, or 0 when the block has none."""
    first, last = a1(block.left + 1, FIRST_ROW + 1), a1(block.left + 1, total_row - 1)
    total: Value = Formula(f"=SUM({first}:{last})") if total_row > FIRST_ROW + 1 else 0
    cells = [Cell(words.total.format(block=block.title)), Cell(total)]
    look = background(block.band) | text_look(block.on_band, bold=True) | placed()
    row = (total_row, total_row + 1)
    return [
        write(sheet.tab_id, total_row, block.left, [cells]),
        repeat(area(sheet.tab_id, row, _columns(block)), look),
        repeat(area(sheet.tab_id, row, _columns(block, 1, 1)), number_format(sheet.money)),
    ]


def block_requests(sheet: Sheet, block: Block, words: SheetWords) -> PlacedBlock:
    """The heading band, the body, then the total, which every Porsi divides by."""
    body_rows = sum(len(group.kinds) + (group.label is not None) for group in block.groups)
    total_row = FIRST_ROW + 1 + body_rows
    headings = [block.title, words.value_heading.format(symbol=sheet.symbol), words.share_heading]
    heading_look = background(block.band) | text_look(block.on_band, bold=True)
    requests = [
        write(sheet.tab_id, FIRST_ROW, block.left, [[Cell(text) for text in headings]]),
        repeat(
            area(sheet.tab_id, (FIRST_ROW, FIRST_ROW + 1), _columns(block)),
            heading_look | placed(centred=True),
        ),
    ]
    if body_rows:
        requests += _body_looks(sheet, block, (FIRST_ROW + 1, total_row))
    body, spans = _body(sheet, block, total_row)
    requests += body + _total(sheet, block, total_row, words)
    return PlacedBlock(requests, total_row, spans)
