"""What each cell holds (design, section 2): typed values, the price columns, Yosan's notes,
closed holdings and the person's own kinds, the row order, the headers and the update time.
All data made up."""

from collections.abc import Iterator, Mapping
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import TypedDict, Unpack

import pytest

from ava.content.sheet_tables import SheetLanguage, SheetTheme
from ava.holdings.worth import Holding, LoanPayment, Price, PriceBook, Worth, worth_on
from ava.metadata.vocabulary import HoldingKind, HoldingSide
from ava.sheet.google_json import JsonValue, Request
from ava.sheet.render import render_update
from ava.sheet.render.holding_rows import FIRST_ROW
from ava.sheet.render.palette import colour, palette_for
from ava.sheet.render.words import WORDS

from ...support.sheet_json import (
    CellValue,
    items_at,
    items_or_empty,
    object_at,
    object_of,
    object_or_empty,
    value_at,
)
from .test_sheet_render_grid import (
    HOLDINGS_TAB,
    SUMMARY_TAB,
    TODAY,
    Evaluator,
    Grid,
    apply,
    book,
    find,
    holding,
    text_in,
    view_of,
)

NAME, AMOUNT, VALUE, PRICE, PRICE_DAY, ADDED, NOTE = 1, 4, 6, 7, 8, 12, 14
ID_WORDS = WORDS[SheetLanguage.ID]


class ViewChanges(TypedDict, total=False):
    """What a test may change on the view it renders (view_of's keyword arguments)."""

    language: SheetLanguage
    home: str
    worth: Worth | None


def _tabs(holdings: list[Holding], **view: Unpack[ViewChanges]) -> dict[int, Grid]:
    return apply(render_update(view_of(holdings, **view)))


def _row(holdings: list[Holding], name: str, **view: Unpack[ViewChanges]) -> dict[int, CellValue]:
    """The holding's cells on the Aset & Hutang tab, by column."""
    grid = _tabs(holdings, **view)[HOLDINGS_TAB]
    row, _ = find(grid, name)
    return {column: value for (at, column), value in grid.items() if at == row}


def _price_cells(requests: list[Request]) -> Iterator[Mapping[str, JsonValue]]:
    """Every cell written to the price column, row by row."""
    for request in requests:
        for row in items_or_empty(request, "updateCells", "rows"):
            for cell in items_at(row, "values")[PRICE : PRICE + 1]:
                yield object_of(cell)


def test_a_name_starting_with_equals_stays_text() -> None:
    name = '=IMPORTXML("https://example.com", "//a")'
    cells = _row([holding(HoldingKind.CASH, "IDR", 5, name=name)], name)
    assert cells[NAME] == {"stringValue": name}


def test_a_value_is_written_as_a_number() -> None:
    cells = _row([holding(HoldingKind.CASH, "IDR", 2_500_000, name="Dompet")], "Dompet")
    assert cells[VALUE] == {"numberValue": 2_500_000}


def test_a_date_is_a_serial_under_a_date_format() -> None:
    requests = render_update(view_of([holding(HoldingKind.CASH, "IDR", 5, name="Dompet")]))
    cells = _row([holding(HoldingKind.CASH, "IDR", 5, name="Dompet")], "Dompet")
    formats: list[JsonValue] = []
    for request in requests:
        look = object_or_empty(request, "repeatCell", "cell", "userEnteredFormat")
        if "numberFormat" not in look:
            continue
        if value_at(request, "repeatCell", "range", "startColumnIndex") == ADDED:
            formats.append(look["numberFormat"])
    assert cells[ADDED] == {"numberValue": 46023}  # 1 Jan 2026, counted from 30 Dec 1899
    assert formats == [{"type": "DATE", "pattern": ID_WORDS.date_pattern}]


@pytest.mark.parametrize(("kind", "unit"), [(HoldingKind.GOLD, "XAU"), (HoldingKind.SILVER, "XAG")])
def test_gold_and_silver_have_a_blank_price_but_their_price_date(
    kind: HoldingKind, unit: str
) -> None:
    cells = _row([holding(kind, unit, 10_000, name="Logam")], "Logam")
    assert PRICE not in cells
    assert cells[PRICE_DAY] == {"numberValue": 46370}  # 14 Dec 2026


def test_foreign_currency_shows_the_rate_used() -> None:
    cells = _row([holding(HoldingKind.FOREIGN_CURRENCY, "USD", 100_000, name="Dolar")], "Dolar")
    assert cells[PRICE] == {"numberValue": 16000.5}


def test_a_yen_homes_rupiah_rate_keeps_its_decimals() -> None:
    requests = render_update(
        view_of([holding(HoldingKind.SAVINGS, "IDR", 5, name="BCA")], home="JPY")
    )
    patterns = [
        value_at(cell, "userEnteredFormat", "numberFormat", "pattern")
        for cell in _price_cells(requests)
        if "userEnteredFormat" in cell
    ]
    assert patterns == ["#,##0.00000"]  # 0.00939 rupiah to the yen


def test_a_closed_holding_has_a_blank_value() -> None:
    closed = holding(HoldingKind.SAVINGS, "IDR", 5, name="Deposito", closed_on=date(2026, 6, 1))
    assert VALUE not in _row([closed], "Deposito")


def test_a_closed_loan_shows_what_was_left_after_its_payments() -> None:
    paid = LoanPayment(date(2026, 5, 1), 1_200_000, typed_position=0)
    closed = holding(
        HoldingKind.LOAN,
        "IDR",
        1_500_000,
        name="Motor",
        closed_on=date(2026, 6, 1),
        payments=[paid],
    )
    assert _row([closed], "Motor")[AMOUNT] == {"numberValue": 300_000}  # not 1,500,000


def test_a_closed_holding_is_grey_and_italic() -> None:
    closed = holding(HoldingKind.SAVINGS, "IDR", 5, name="Deposito", closed_on=date(2026, 6, 1))
    muted = colour(palette_for(SheetTheme.FF4).muted)
    looks: list[Mapping[str, JsonValue]] = []
    for request in render_update(view_of([closed])):
        if object_or_empty(request, "repeatCell", "range").get("startRowIndex") != FIRST_ROW:
            continue
        look = object_at(request, "repeatCell", "cell", "userEnteredFormat")
        text_format = object_or_empty(look, "textFormat")
        if text_format.get("italic"):
            looks.append(text_format)
    assert looks == [{"italic": True, "foregroundColorStyle": muted}]


def test_a_custom_kind_shows_its_own_name_under_non_liquid() -> None:
    shares = holding(HoldingKind.OTHER, "IDR", 5, name="Saham BBCA", custom_kind_name="Saham")
    tabs = _tabs([shares, holding(HoldingKind.CASH, "IDR", 5)])
    assert _row([shares], "Saham BBCA")[0] == {"stringValue": "Saham"}
    assert find(tabs[SUMMARY_TAB], "Saham")[0] > find(tabs[SUMMARY_TAB], ID_WORDS.non_liquid)[0]


def _stale_book(unit: str, home: str, day: date) -> Price | None:
    price = book(unit, home, day)
    old = datetime.combine(TODAY - timedelta(days=5), datetime.min.time(), UTC)
    return None if price is None else Price(price.price, old, "test")


@pytest.mark.parametrize(
    ("kept", "price_book", "note"),
    [
        (holding(HoldingKind.PROPERTY, "IDR", 5, yearly_rate_bps=800), book, "perkiraan (+8%/thn)"),
        (
            holding(HoldingKind.VEHICLE, "IDR", 5, yearly_rate_bps=-750),
            book,
            "perkiraan (-7,5%/thn)",
        ),
        (holding(HoldingKind.FOREIGN_CURRENCY, "USD", 5), _stale_book, "harga 5 hari lalu"),
        (holding(HoldingKind.FOREIGN_CURRENCY, "MYR", 5), book, "belum ada harga"),
        (holding(HoldingKind.CASH, "IDR", 5), book, None),
    ],
    ids=["estimate", "falling estimate", "stale price", "no price", "nothing to say"],
)
def test_yosans_note_says_why_a_value_needs_care(
    kept: Holding, price_book: PriceBook, note: str | None
) -> None:
    worth = worth_on([kept], price_book, "IDR", TODAY)
    cells = _row([kept], kept.name, worth=worth)
    assert cells.get(NOTE) == (None if note is None else {"stringValue": note})


def test_rows_are_owned_first_then_by_kind_then_name() -> None:
    holdings = [
        holding(HoldingKind.LOAN, "IDR", 5, name="KPR"),
        holding(HoldingKind.SAVINGS, "IDR", 5, name="b tabungan"),
        holding(HoldingKind.SAVINGS, "IDR", 5, name="A tabungan"),
        holding(HoldingKind.CASH, "IDR", 5, name="Dompet"),
        holding(HoldingKind.OTHER, "IDR", 5, name="Arisan", side=HoldingSide.OWED),
    ]
    grid = _tabs(holdings)[HOLDINGS_TAB]
    names = [text_in(grid[(row, NAME)]) for row in range(FIRST_ROW, FIRST_ROW + len(holdings))]
    assert names == ["Dompet", "A tabungan", "b tabungan", "KPR", "Arisan"]


@pytest.mark.parametrize(("home", "header"), [("IDR", "NILAI (Rp)"), ("JPY", "NILAI (¥)")])
def test_the_value_header_names_the_home_currencys_symbol(home: str, header: str) -> None:
    grid = _tabs([holding(HoldingKind.CASH, home, 5)], home=home)[HOLDINGS_TAB]
    assert grid[(FIRST_ROW - 1, VALUE)] == {"stringValue": header}


@pytest.mark.parametrize(
    ("language", "line"),
    [
        (SheetLanguage.ID, "Diperbarui oleh Yosan: 14 Des 2026 10:32"),
        (SheetLanguage.EN, "Updated by Yosan: 14 Dec 2026 10:32"),
        (SheetLanguage.JA, "Yosanが更新: 2026年12月14日 10:32"),
    ],
)
def test_the_update_time_is_in_the_persons_zone_and_the_sheets_language(
    language: SheetLanguage, line: str
) -> None:
    tabs = _tabs([holding(HoldingKind.CASH, "IDR", 5)], language=language)  # 03:32 UTC, Jakarta
    assert tabs[SUMMARY_TAB][(1, 1)] == tabs[HOLDINGS_TAB][(1, 1)] == {"stringValue": line}


def test_the_liquid_share_is_the_cash_like_kinds_over_what_is_owned() -> None:
    holdings = [
        holding(HoldingKind.CASH, "IDR", 100),
        holding(HoldingKind.SAVINGS, "IDR", 200),
        holding(HoldingKind.PROPERTY, "IDR", 600),
        holding(HoldingKind.OTHER, "IDR", 100, custom_kind_name="Kas kecil"),
    ]
    tabs = _tabs(holdings)
    row, column = find(tabs[SUMMARY_TAB], ID_WORDS.liquid_share)
    assert Evaluator(tabs, SheetLanguage.ID).cell(row, column + 1) == Decimal("0.3")


def test_the_debt_ratio_is_zero_when_nothing_is_owned() -> None:
    tabs = _tabs([holding(HoldingKind.LOAN, "IDR", 500)])
    row, column = find(tabs[SUMMARY_TAB], ID_WORDS.debt_ratio)
    assert Evaluator(tabs, SheetLanguage.ID).cell(row, column + 1) == 0


def test_the_summary_lists_only_kinds_with_a_value_today() -> None:
    closed = holding(HoldingKind.VEHICLE, "IDR", 5, closed_on=date(2026, 6, 1))
    tabs = _tabs([closed, holding(HoldingKind.CASH, "IDR", 5)])
    kinds = {
        value.get("stringValue") for (_, column), value in tabs[SUMMARY_TAB].items() if column == 1
    }
    assert "Kendaraan" not in kinds
    assert "Tunai" in kinds
