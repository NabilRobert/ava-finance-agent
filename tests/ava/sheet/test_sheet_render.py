"""The batch's shape (design, sections 2 and 5): the locale first, both tabs renamed by id,
both cleared whole before anything is written, formulas spelt for the locale, plain field
masks, a colour on every written cell, and a payload that stays small. All data made up."""

import json
import re
import unicodedata
from collections.abc import Iterator
from datetime import date

import pytest

from ava.content.sheet_tables import SheetLanguage
from ava.holdings.worth import Holding
from ava.metadata.vocabulary import HoldingKind, HoldingSide
from ava.sheet.google_json import JsonValue, Request
from ava.sheet.render import TEMPLATE_ROWS, render_update
from ava.sheet.render.holding_rows import FIRST_ROW, PIXELS_PER_CHARACTER
from ava.sheet.render.page import TITLE_COLUMN
from ava.sheet.render.summary import COLUMN_CHARACTERS

from ...support.sheet_json import (
    CellValue,
    cell_value_of,
    int_at,
    items_at,
    items_or_empty,
    object_at,
    object_of,
    object_or_empty,
    text_at,
    value_at,
)
from .test_sheet_render_grid import (
    HOLDINGS_TAB,
    SUMMARY_TAB,
    apply,
    holding,
    view_of,
)

# Two thirds of the 300,000 characters a per-cell write passed in the API test (design,
# section 5), with every column of every row filled: the worst case.
PAYLOAD_LIMIT = 200_000
PLAIN_MASK = re.compile(r"[A-Za-z]+(\.[A-Za-z]+)*(,[A-Za-z]+(\.[A-Za-z]+)*)*")


def _portfolio() -> list[Holding]:
    return [
        holding(HoldingKind.CASH, "IDR", 2_500_000),
        holding(HoldingKind.GOLD, "XAU", 10_000),
        holding(HoldingKind.PROPERTY, "IDR", 420_000_000, yearly_rate_bps=800),
        holding(HoldingKind.LOAN, "IDR", 250_000_000),
        holding(HoldingKind.OTHER, "IDR", 1_000_000, side=HoldingSide.OWED),
    ]


def _render(language: SheetLanguage = SheetLanguage.ID) -> list[Request]:
    return render_update(view_of(_portfolio(), language))


def _values(requests: list[Request]) -> Iterator[tuple[int, int, int, CellValue]]:
    """Every written cell: its tab, row, column and value."""
    for request in requests:
        update = object_or_empty(request, "updateCells")
        for row_offset, row in enumerate(items_or_empty(update, "rows")):
            for column_offset, cell in enumerate(items_at(row, "values")):
                if "userEnteredValue" in object_of(cell):
                    start = object_at(update, "start")
                    row_index, column = (
                        int_at(start, "rowIndex") + row_offset,
                        int_at(start, "columnIndex") + column_offset,
                    )
                    value = cell_value_of(value_at(cell, "userEnteredValue"))
                    yield int_at(start, "sheetId"), row_index, column, value


def _formulas(requests: list[Request]) -> list[str]:
    return [value["formulaValue"] for *_, value in _values(requests) if "formulaValue" in value]


def _masks(part: JsonValue) -> Iterator[str]:
    """Every "fields" mask anywhere in the requests."""
    inner_parts: list[JsonValue] = []
    if isinstance(part, dict):
        if "fields" in part:
            yield str(part["fields"])
        inner_parts = list(part.values())
    elif isinstance(part, list):
        inner_parts = part
    for inner in inner_parts:
        yield from _masks(inner)


@pytest.mark.parametrize(
    ("language", "locale"),
    [(SheetLanguage.ID, "in_ID"), (SheetLanguage.EN, "en_US"), (SheetLanguage.JA, "ja_JP")],
)
def test_the_locale_is_set_first_from_the_sheets_language(
    language: SheetLanguage, locale: str
) -> None:
    first = _render(language)[0]
    assert first == {
        "updateSpreadsheetProperties": {"properties": {"locale": locale}, "fields": "locale"}
    }


@pytest.mark.parametrize(
    ("language", "names"),
    [
        (SheetLanguage.ID, ("Ringkasan", "Aset & Hutang")),
        (SheetLanguage.EN, ("Summary", "Assets & Debts")),
        (SheetLanguage.JA, ("概要", "資産と負債")),
    ],
)
def test_both_tabs_are_renamed_by_id_right_after_the_locale(
    language: SheetLanguage, names: tuple[str, str]
) -> None:
    renames = [object_at(request, "updateSheetProperties") for request in _render(language)[1:3]]
    assert [
        (value_at(rename, "properties", "sheetId"), value_at(rename, "properties", "title"))
        for rename in renames
    ] == [
        (SUMMARY_TAB, names[0]),
        (HOLDINGS_TAB, names[1]),
    ]
    assert all("title" in text_at(rename, "fields").split(",") for rename in renames)


def test_both_tabs_are_cleared_whole_before_anything_is_written() -> None:
    updates = [
        object_at(request, "updateCells") for request in _render() if "updateCells" in request
    ]
    clears = [update for update in updates if "range" in update]
    assert [update["range"] for update in updates[:2]] == [
        {"sheetId": SUMMARY_TAB},
        {"sheetId": HOLDINGS_TAB},
    ]
    assert len(clears) == 2
    assert {"userEnteredValue", "userEnteredFormat"} <= set(text_at(clears[0], "fields").split(","))


def test_a_shorter_write_leaves_no_row_of_a_longer_one() -> None:
    longer = [holding(HoldingKind.CASH, "IDR", amount) for amount in range(1, 11)]
    tabs = apply(render_update(view_of(longer)))
    apply(render_update(view_of(longer[:2])), tabs)
    assert max(row for row, _ in tabs[HOLDINGS_TAB]) == FIRST_ROW + 1


@pytest.mark.parametrize(
    ("language", "separator", "other"),
    [(SheetLanguage.ID, ";", ","), (SheetLanguage.EN, ",", ";"), (SheetLanguage.JA, ",", ";")],
)
def test_formulas_use_the_locales_argument_separator(
    language: SheetLanguage, separator: str, other: str
) -> None:
    formulas = _formulas(_render(language))
    assert any(separator in formula for formula in formulas)
    assert not [formula for formula in formulas if other in formula]


def test_no_formula_holds_a_word() -> None:
    assert not [formula for formula in _formulas(_render()) if '"' in formula]


def test_every_field_mask_is_a_plain_dotted_path() -> None:
    masks = list(_masks(_render()))
    assert masks
    assert [mask for mask in masks if not PLAIN_MASK.fullmatch(mask)] == []


def test_every_written_cell_gets_its_own_text_colour() -> None:
    requests = _render()
    coloured: set[tuple[int, int, int]] = set()
    for request in requests:
        repeat = request.get("repeatCell")
        if repeat is None or "foregroundColorStyle" not in text_at(repeat, "fields"):
            continue
        grid = object_at(repeat, "range")
        for row in range(int_at(grid, "startRowIndex"), int_at(grid, "endRowIndex")):
            for column in range(int_at(grid, "startColumnIndex"), int_at(grid, "endColumnIndex")):
                coloured.add((int_at(grid, "sheetId"), row, column))
    written = {(tab, row, column) for tab, row, column, _ in _values(requests)}
    assert written - coloured == set()


def test_a_hundred_holdings_stay_well_under_the_payload_limit() -> None:
    kinds = list(HoldingKind)
    holdings = [
        holding(
            kinds[index % len(kinds)],
            {HoldingKind.GOLD: "XAU", HoldingKind.SILVER: "XAG"}.get(
                kinds[index % len(kinds)], "USD"
            ),
            1_000_000 + index,
            name=f"Holding number {index} with a fairly long name",
            description="200 m², warisan dari orang tua, dekat jalan raya",
            yearly_rate_bps=750 if index % 3 else None,
            closed_on=date(2026, 6, 1) if index % 10 == 0 else None,
            purchase_price_minor=300_000_000,
            purchase_currency="IDR",
            purchase_on=date(2020, 3, 1),
        )
        for index in range(100)
    ]
    for language in SheetLanguage:
        assert len(json.dumps(render_update(view_of(holdings, language)))) < PAYLOAD_LIMIT


def _row_count_change(requests: list[Request]) -> tuple[int, int | None]:
    """Where the holdings tab's properties come in the batch, and the row count they set."""
    for index, request in enumerate(requests):
        properties = object_or_empty(request, "updateSheetProperties", "properties")
        if properties.get("sheetId") == HOLDINGS_TAB:
            grid = object_at(properties, "gridProperties")
            return index, int_at(grid, "rowCount") if "rowCount" in grid else None
    raise AssertionError("the holdings tab's properties are missing")


def test_rows_past_the_templates_grid_grow_it_before_anything_is_written() -> None:
    closed = [
        holding(HoldingKind.SAVINGS, "IDR", 5, closed_on=date(2026, 6, 1))
        for _ in range(TEMPLATE_ROWS)
    ]
    requests = render_update(view_of(closed))
    index, row_count = _row_count_change(requests)
    first_write = next(at for at, request in enumerate(requests) if "updateCells" in request)
    assert row_count == FIRST_ROW + TEMPLATE_ROWS
    assert index < first_write


def test_rows_that_fit_still_set_the_templates_grid_so_a_shrunk_one_is_put_back() -> None:
    _, row_count = _row_count_change(_render())
    assert row_count == TEMPLATE_ROWS


NOTE_ROW = 2  # row 3: the title, the update time, then how to change assets
WEB_WORDS = {SheetLanguage.ID: "web", SheetLanguage.EN: "web", SheetLanguage.JA: "ウェブ"}


def _summary_cells(language: SheetLanguage) -> dict[tuple[int, int], CellValue]:
    return {
        (row, column): value
        for tab, row, column, value in _values(_render(language))
        if tab == SUMMARY_TAB
    }


def _note(cells: dict[tuple[int, int], CellValue]) -> str:
    note = cells[(NOTE_ROW, TITLE_COLUMN)].get("stringValue")
    assert note is not None, "the note is written as text"
    return note


@pytest.mark.parametrize("language", list(SheetLanguage))
def test_the_summary_says_assets_change_on_telegram_whatsapp_or_the_web(
    language: SheetLanguage,
) -> None:
    """Bug 159: since 1.2 WhatsApp changes assets too, as the Catatan tab already says."""
    note = _note(_summary_cells(language))
    assert all(chat in note for chat in ("Telegram", "WhatsApp", WEB_WORDS[language]))


def _width_in_characters(text: str) -> int:
    """Arial 10's average characters; a full-width character (Japanese) counts as two."""
    return sum(2 if unicodedata.east_asian_width(c) in ("W", "F") else 1 for c in text)


@pytest.mark.parametrize("language", list(SheetLanguage))
def test_the_summary_note_fits_the_empty_cells_to_its_right(language: SheetLanguage) -> None:
    """The note doesn't wrap, so it runs on over the cells beside it while they're empty.
    It's in 9-point type, narrower than the 10-point average the widths are measured in."""
    cells = _summary_cells(language)
    note = _note(cells)
    beside = [column for row, column in cells if row <= NOTE_ROW and column > TITLE_COLUMN]
    visible = COLUMN_CHARACTERS[TITLE_COLUMN:]
    assert beside == []
    assert _width_in_characters(note) * PIXELS_PER_CHARACTER <= sum(visible) * PIXELS_PER_CHARACTER
