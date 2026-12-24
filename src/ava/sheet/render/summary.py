"""The "Ringkasan" tab: the top lines, ASET and UTANG side by side, net worth in a dark box,
the indicators and the footer (design, section 2; the preview's preview_summary.py).

The two blocks are in summary_blocks.py. Indikator gives figures only, with no labels or
thresholds, since those would be advice (D56). What counts as liquid is worth.is_liquid's
answer, the same as the Assets page's (D95, D103), never a list of its own.
"""

from ava.holdings.asset_units import CURRENCY_SYMBOLS
from ava.holdings.worth import is_liquid
from ava.metadata.vocabulary import HoldingSide
from ava.sheet.google_json import SheetsJson
from ava.sheet.render.cells import (
    Cell,
    Formula,
    Request,
    area,
    background,
    money_pattern,
    number_format,
    placed,
    repeat,
    size,
    text_look,
    write,
)
from ava.sheet.render.holding_rows import PIXELS_PER_CHARACTER, kind_label, sort_key
from ava.sheet.render.page import top_requests, updated_line
from ava.sheet.render.palette import Palette
from ava.sheet.render.summary_blocks import (
    FIRST_ROW,
    SHARE_PATTERN,
    Block,
    Group,
    PlacedBlock,
    Sheet,
    a1,
    block_requests,
    quoted_tab,
)
from ava.sheet.render.view import SheetView
from ava.sheet.render.words import METALS_SOURCE_URL, SheetWords

OWNED_LEFT, OWED_LEFT = 1, 5  # columns B and F, as the statement template
SIDE_COLUMN = 8  # I, hidden: the words the formulas match, as _side_cells writes them
HIDDEN_WORDS = 4  # owned, owed, liquid, non-liquid
WIDTH = SIDE_COLUMN + 1
COLUMN_CHARACTERS = (14, 30, 17, 9, 3, 24, 19, 22)  # the preview's widths, A to H
NET_WORTH_POINTS = 12  # at 14 pt Google grows the row, which stretches the ASET row beside it
INDICATOR_HEADING_POINTS = 13
SMALL_POINTS = 8
GAP_ROWS = 2  # net worth and the indicators start two rows under their block's total
FOOTER_ROWS_DOWN = 7  # under ASET's total: past the indicators' heading, two lines and note


def _kinds_held(view: SheetView, side: HoldingSide) -> list[tuple[str, bool]]:
    """Each kind with a value today and whether it is liquid, in the tab's order. A kind
    whose holdings answer differently (D103) is listed once for each answer."""
    holdings = [line.holding for line in view.worth.lines if line.value is not None]
    kinds: dict[tuple[str, bool], None] = {}
    for holding in sorted(holdings, key=sort_key):
        if holding.side == side:
            kinds[(kind_label(holding, view.language), is_liquid(holding))] = None
    return list(kinds)


def _blocks(view: SheetView, words: SheetWords, palette: Palette) -> tuple[Block, Block]:
    """ASET with LIKUID then NON-LIKUID; UTANG with its kinds alone."""
    owned_kinds = _kinds_held(view, HoldingSide.OWNED)
    liquid = [kind for kind, counts_as_liquid in owned_kinds if counts_as_liquid]
    other = [kind for kind, counts_as_liquid in owned_kinds if not counts_as_liquid]
    owed = [kind for kind, _ in _kinds_held(view, HoldingSide.OWED)]
    owned_side, owed_side, liquid_word, non_liquid_word = (
        a1(SIDE_COLUMN, FIRST_ROW + offset, fixed=True) for offset in range(HIDDEN_WORDS)
    )
    owed_groups = [Group(None, owed)]
    owned_groups = [
        Group(words.liquid, liquid, liquid_word),
        Group(words.non_liquid, other, non_liquid_word),
    ]
    return (
        Block(OWNED_LEFT, words.assets, palette.brand, palette.on_brand, owned_side, owned_groups),
        Block(OWED_LEFT, words.debts, palette.accent, palette.on_accent, owed_side, owed_groups),
    )


def _cell(sheet: Sheet, row: int, column: int, look: SheetsJson) -> Request:
    return repeat(area(sheet.tab_id, (row, row + 1), (column, column + 1)), look | placed())


def _side_cells(sheet: Sheet, words: SheetWords) -> list[Request]:
    """The words the kind totals match on, in a hidden column: each side's (the holdings'
    column D), then each owned group's (their column Q, D103)."""
    rows = (FIRST_ROW, FIRST_ROW + HIDDEN_WORDS)
    hidden = [words.owned, words.owed, words.liquid, words.non_liquid]
    return [
        write(sheet.tab_id, FIRST_ROW, SIDE_COLUMN, [[Cell(word)] for word in hidden]),
        repeat(area(sheet.tab_id, rows, (SIDE_COLUMN, WIDTH)), text_look(sheet.palette.ink)),
        size(sheet.tab_id, "COLUMNS", SIDE_COLUMN, PIXELS_PER_CHARACTER, hidden=True),
    ]


def _net_worth(
    sheet: Sheet, owned: PlacedBlock, owed: PlacedBlock, words: SheetWords
) -> list[Request]:
    """The statement's net assets box, under UTANG: the one figure people look for."""
    row, palette = owed.total_row + GAP_ROWS, sheet.palette
    figure = f"={a1(OWNED_LEFT + 1, owned.total_row)}-{a1(OWED_LEFT + 1, owed.total_row)}"
    cells = [Cell(words.net_worth), Cell(Formula(figure)), Cell(words.net_worth_note)]
    box = background(palette.ledge)
    strong = text_look(palette.on_brand, points=NET_WORTH_POINTS, bold=True)
    note = text_look(palette.on_brand_muted, points=SMALL_POINTS, bold=True)
    return [
        write(sheet.tab_id, row, OWED_LEFT, [cells]),
        _cell(sheet, row, OWED_LEFT, box | strong),
        _cell(sheet, row, OWED_LEFT + 1, box | strong | number_format(sheet.money)),
        _cell(sheet, row, OWED_LEFT + 2, box | note),
    ]


def _figures_only(words: SheetWords, liquid_kinds: list[str]) -> str:
    """The note under the indicators: the kinds LIKUID holds for this person, or none."""
    if not liquid_kinds:
        return words.figures_only_plain
    return words.figures_only.format(kinds=words.list_separator.join(liquid_kinds))


def _indicators(
    sheet: Sheet, owned: PlacedBlock, owed: PlacedBlock, words: SheetWords, liquid_kinds: list[str]
) -> list[Request]:
    """Debt to assets, and the LIKUID rows' sum over TOTAL ASET: no kind name is typed."""
    row, palette, separator = owned.total_row + GAP_ROWS, sheet.palette, sheet.separator
    owned_total, owed_total = a1(OWNED_LEFT + 1, owned.total_row), a1(OWED_LEFT + 1, owed.total_row)
    liquid_first, liquid_last = owned.spans[0]
    liquid = f"SUM({a1(OWNED_LEFT + 1, liquid_first)}:{a1(OWNED_LEFT + 1, liquid_last)})"
    lines = (
        (words.debt_ratio, f"=IFERROR({owed_total}/{owned_total}{separator}0)"),
        (words.liquid_share, f"=IFERROR({liquid}/{owned_total}{separator}0)"),
    )
    heading = text_look(palette.link, points=INDICATOR_HEADING_POINTS, bold=True)
    figure = (
        text_look(palette.ink, bold=True) | background(palette.sunk) | number_format(SHARE_PATTERN)
    )
    requests = [
        write(sheet.tab_id, row, OWNED_LEFT, [[Cell(words.indicators)]]),
        _cell(sheet, row, OWNED_LEFT, heading),
    ]
    for offset, (label, formula) in enumerate(lines, start=1):
        requests.append(
            write(sheet.tab_id, row + offset, OWNED_LEFT, [[Cell(label), Cell(Formula(formula))]])
        )
        requests.append(_cell(sheet, row + offset, OWNED_LEFT, text_look(palette.ink)))
        requests.append(_cell(sheet, row + offset, OWNED_LEFT + 1, figure))
    note_row = row + len(lines) + 1
    requests.append(
        write(sheet.tab_id, note_row, OWNED_LEFT, [[Cell(_figures_only(words, liquid_kinds))]])
    )
    requests.append(
        _cell(
            sheet, note_row, OWNED_LEFT, text_look(palette.muted, points=SMALL_POINTS, italic=True)
        )
    )
    return requests


def _footer(sheet: Sheet, row: int, words: SheetWords, excluded: int) -> list[Request]:
    """What's left out for want of a price, then the price sources, goldprice.dev linked (D53)."""
    muted = text_look(sheet.palette.muted, points=SMALL_POINTS)
    credit = text_look(sheet.palette.brand, points=SMALL_POINTS, link=METALS_SOURCE_URL)
    lines = [(words.excluded.format(count=excluded), muted)] if excluded else []
    lines += [(words.metals_credit, credit), (words.rates_credit, muted)]
    requests: list[Request] = []
    for offset, (text, look) in enumerate(lines):
        requests.append(write(sheet.tab_id, row + offset, OWNED_LEFT, [[Cell(text)]]))
        requests.append(_cell(sheet, row + offset, OWNED_LEFT, look))
    return requests


def summary_requests(view: SheetView, words: SheetWords, palette: Palette) -> list[Request]:
    """Everything the tab shows, written into a tab cleared just before."""
    sheet = Sheet(
        tab_id=view.summary_tab_id,
        separator=words.separator,
        holdings_tab=quoted_tab(view.tab_title(words.holdings_tab)),
        money=money_pattern(view.home),
        symbol=CURRENCY_SYMBOLS[view.home],
        palette=palette,
    )
    lines = (words.summary_title, updated_line(view, words), words.how_to_change)
    requests = top_requests(sheet.tab_id, palette, WIDTH, lines) + _side_cells(sheet, words)
    owned_block, owed_block = _blocks(view, words, palette)
    owned, owed = (
        block_requests(sheet, owned_block, words),
        block_requests(sheet, owed_block, words),
    )
    requests += owned.requests + owed.requests
    requests += _net_worth(sheet, owned, owed, words)
    liquid_kinds = owned_block.groups[0].kinds
    requests += _indicators(sheet, owned, owed, words, liquid_kinds)
    requests += _footer(sheet, owned.total_row + FOOTER_ROWS_DOWN, words, view.worth.excluded)
    for column, characters in enumerate(COLUMN_CHARACTERS):
        requests.append(size(sheet.tab_id, "COLUMNS", column, characters * PIXELS_PER_CHARACTER))
    return requests
