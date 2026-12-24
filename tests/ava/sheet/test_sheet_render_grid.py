"""The sheet's numbers match Yosan's (design, section 7, A6a done-when 2): every kind's total,
TOTAL ASET, TOTAL UTANG and the net worth, read back from the written formulas, equal the
worth function with 0 difference, in id, en and ja, with rupiah and yen homes.

The requests are applied to an in-memory grid, and the few formulas the renderer writes
(SUMPRODUCT, SUM, IFERROR, minus, divide) are worked out here in exact decimals, splitting
arguments on the locale's separator, so a formula spelt for another locale fails to read.
The builders here are shared by the other test_sheet_render tests. All data is made up.
"""

import random
import re
import uuid
from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass, replace
from datetime import UTC, date, datetime
from decimal import Decimal

import pytest

from ava.content.sheet_tables import SheetLanguage, SheetTheme
from ava.holdings.worth import Holding, Price, Worth, worth_on
from ava.metadata.vocabulary import HoldingKind, HoldingSide
from ava.sheet.google_json import Request
from ava.sheet.render import SheetView, render_update
from ava.sheet.render.holding_rows import kind_label
from ava.sheet.render.words import WORDS

from ...support.sheet_json import (
    CellValue,
    cell_value_of,
    int_at,
    items_at,
    object_at,
    object_of,
    text_at,
    value_at,
)

TODAY = date(2026, 12, 14)
FRESH = datetime(2026, 12, 14, 6, tzinfo=UTC)
SUMMARY_TAB, HOLDINGS_TAB = 11, 22
VALUE_COLUMN = 6  # G, the holdings' Nilai
# A unit's price in each home; MYR has none, so its holdings have no price yet.
PRICES = {
    ("XAU", "IDR"): Decimal("1600050.123456789"),
    ("XAG", "IDR"): Decimal("18843.98765"),
    ("USD", "IDR"): Decimal("16000.5"),
    ("JPY", "IDR"): Decimal("106.493848"),
    ("XAU", "JPY"): Decimal("15024.37"),
    ("XAG", "JPY"): Decimal("176.95"),
    ("USD", "JPY"): Decimal("150.24"),
    ("IDR", "JPY"): Decimal("0.009390"),
}
CUSTOM_KINDS = ("Saham", "Kripto", "Reksa dana")
PORTFOLIOS = 15
SEED = 20261214


# Each tab's cells by (row, column), counted from 0.
type Grid = dict[tuple[int, int], CellValue]


def book(unit: str, home: str, _day: date) -> Price | None:
    price = PRICES.get((unit, home))
    return None if price is None else Price(price, FRESH, "test")


def holding(kind: HoldingKind, unit: str, amount: int, **changes: object) -> Holding:
    made = Holding(
        holding_id=uuid.uuid4(),
        side=HoldingSide.OWED if kind == HoldingKind.LOAN else HoldingSide.OWNED,
        kind=kind,
        name=kind.value,
        unit=unit,
        added_on=date(2026, 1, 1),
        closed_on=None,
        yearly_rate_bps=None,
        amounts=[(date(2026, 1, 1), amount)],
    )
    return replace(made, **changes)


def view_of(
    holdings: list[Holding],
    language: SheetLanguage = SheetLanguage.ID,
    home: str = "IDR",
    worth: Worth | None = None,
) -> SheetView:
    return SheetView(
        language=language,
        theme=SheetTheme.FF4,
        home=home,
        time_zone="Asia/Jakarta",
        updated_at=datetime(2026, 12, 14, 3, 32, tzinfo=UTC),
        worth=worth or worth_on(holdings, book, home, TODAY),
        holdings=holdings,
        summary_tab_id=SUMMARY_TAB,
        holdings_tab_id=HOLDINGS_TAB,
    )


def apply(requests: Sequence[Request], tabs: dict[int, Grid] | None = None) -> dict[int, Grid]:
    """Each tab's cell values after the requests, as Google would keep them."""
    tabs = tabs if tabs is not None else defaultdict(dict)
    for request in requests:
        written = request.get("updateCells")
        if written is None:
            continue
        update = object_of(written)
        if "range" in update:
            tabs[int_at(update, "range", "sheetId")].clear()
            continue
        start, grid = object_at(update, "start"), tabs[int_at(update, "start", "sheetId")]
        for row_offset, row in enumerate(items_at(update, "rows")):
            for column_offset, cell in enumerate(items_at(row, "values")):
                key = (
                    int_at(start, "rowIndex") + row_offset,
                    int_at(start, "columnIndex") + column_offset,
                )
                if "userEnteredValue" in object_of(cell):
                    grid[key] = cell_value_of(value_at(cell, "userEnteredValue"))
                elif "userEnteredValue" in text_at(update, "fields"):
                    grid.pop(key, None)  # a look-only write keeps values
    return tabs


def find(grid: Grid, text: str) -> tuple[int, int]:
    return next(key for key, value in grid.items() if value.get("stringValue") == text)


def text_in(value: CellValue) -> str:
    """The text a cell holds; the test fails if it holds none."""
    assert "stringValue" in value, f"no text in {value}"
    return value["stringValue"]


def _number(value: CellValue) -> Decimal:
    number = value.get("numberValue", 0)
    return Decimal(int(number)) if float(number).is_integer() else Decimal(repr(number))


def _split_top(text: str, operator: str) -> tuple[str, str] | None:
    """The last `operator` outside brackets, splitting the text in two."""
    depth = 0
    for index in range(len(text) - 1, -1, -1):
        depth += {")": 1, "(": -1}.get(text[index], 0)
        if depth == 0 and text[index] == operator:
            return text[:index], text[index + 1 :]
    return None


@dataclass
class Evaluator:
    tabs: dict[int, Grid]
    language: SheetLanguage

    def cell(self, row: int, column: int) -> Decimal:
        value = self.tabs[SUMMARY_TAB].get((row, column), {})
        if "formulaValue" in value:
            return self.formula(value["formulaValue"])
        return _number(value)

    def formula(self, text: str) -> Decimal:
        return self._expression(text.removeprefix("="))

    def _expression(self, text: str) -> Decimal:
        separator = WORDS[self.language].separator
        if fallback := re.fullmatch(rf"IFERROR\((.+){re.escape(separator)}0\)", text):
            try:
                return self._expression(fallback[1])
            except ArithmeticError:
                return Decimal(0)
        if text.startswith("SUMPRODUCT("):
            return self._sum_matching(text)
        for operator in "-/":
            if parts := _split_top(text, operator):
                left, right = (self._expression(part) for part in parts)
                return left - right if operator == "-" else left / right
        if span := re.fullmatch(r"SUM\(([A-Z])(\d+):\1(\d+)\)", text):
            rows = range(int(span[2]) - 1, int(span[3]))
            return sum((self.cell(row, ord(span[1]) - ord("A")) for row in rows), Decimal(0))
        return self.cell(*_cell_at(text))

    def _sum_matching(self, text: str) -> Decimal:
        """Column G where every matched column (A, D and, under ASET, Q) equals its cell, as
        Sheets' `=` compares: whole text, any case, no wildcards."""
        tab = re.escape("'" + WORDS[self.language].holdings_tab + "'")
        factor = rf"\({tab}!([A-Z])(\d+):\1=(\S+?)\)"
        any_factor = rf"\({tab}![A-Z]\d+:[A-Z]=\S+?\)"  # the shape alone, for the whole
        shape = rf"SUMPRODUCT\(((?:{any_factor}\*)+){tab}!G(\d+):G\)"
        match = re.fullmatch(shape, text)
        assert match, f"not an exact-match sum: {text}"
        wanted = {
            ord(column) - ord("A"): self._text(reference).casefold()
            for column, _, reference in re.findall(factor, match[1])
        }
        first_row, holdings, total = int(match[2]) - 1, self.tabs[HOLDINGS_TAB], Decimal(0)
        for (row, column), value in holdings.items():
            if column != VALUE_COLUMN or row < first_row:
                continue
            found = {at: self._holding_text(row, at) for at in wanted}
            if found == wanted:
                total += _number(value)
        return total

    def _holding_text(self, row: int, column: int) -> str:
        return self.tabs[HOLDINGS_TAB].get((row, column), {}).get("stringValue", "").casefold()

    def _text(self, reference: str) -> str:
        return text_in(self.tabs[SUMMARY_TAB][_cell_at(reference)])


def _cell_at(reference: str) -> tuple[int, int]:
    match = re.fullmatch(r"\$?([A-Z])\$?(\d+)", reference)
    assert match, f"not a cell: {reference}"
    return int(match[2]) - 1, ord(match[1]) - ord("A")


def _random_holding(rng: random.Random, home: str) -> Holding:
    kind = rng.choice(list(HoldingKind))
    units = {HoldingKind.GOLD: ["XAU"], HoldingKind.SILVER: ["XAG"]}
    foreign = [unit for unit in ("USD", "JPY", "IDR", "MYR") if unit != home]
    unit = rng.choice(
        units.get(kind, foreign if kind == HoldingKind.FOREIGN_CURRENCY else [home, home, "USD"])
    )
    side = rng.choice(list(HoldingSide)) if kind == HoldingKind.OTHER else None
    custom = rng.choice(CUSTOM_KINDS) if kind == HoldingKind.OTHER and rng.random() < 0.4 else None
    is_typed = kind not in (HoldingKind.GOLD, HoldingKind.SILVER, HoldingKind.FOREIGN_CURRENCY)
    changes: dict[str, object] = {
        "name": f"{kind.value} {rng.randint(1, 99)}",
        "custom_kind_name": custom,
        "closed_on": date(2026, 6, 1) if rng.random() < 0.15 else None,
        "yearly_rate_bps": rng.randint(-5000, 5000) if is_typed and rng.random() < 0.3 else None,
    }
    if side is not None:
        changes["side"] = side
    return holding(kind, unit, rng.randint(1, 3_000_000_000), **changes)


def portfolios(home: str) -> list[list[Holding]]:
    rng = random.Random(SEED)
    return [
        [_random_holding(rng, home) for _ in range(rng.randint(3, 25))] for _ in range(PORTFOLIOS)
    ]


def _expected_kind_totals(view: SheetView) -> dict[tuple[str, HoldingSide], int]:
    totals: dict[tuple[str, HoldingSide], int] = defaultdict(int)
    for line in view.worth.lines:
        if line.value is not None:
            totals[(kind_label(line.holding, view.language), line.holding.side)] += line.value
    return dict(totals)


def _sheet_kind_totals(view: SheetView) -> dict[tuple[str, HoldingSide], int]:
    tabs = apply(render_update(view))
    evaluator = Evaluator(tabs, view.language)
    totals: dict[tuple[str, HoldingSide], int] = {}
    for (row, column), value in tabs[SUMMARY_TAB].items():
        if value.get("formulaValue", "").startswith("=SUMPRODUCT("):
            kind = text_in(tabs[SUMMARY_TAB][(row, column - 1)])
            side = HoldingSide.OWNED if column == 2 else HoldingSide.OWED
            totals[(kind, side)] = int(evaluator.cell(row, column))
    return totals


LANGUAGES_AND_HOMES = [(language, home) for language in SheetLanguage for home in ("IDR", "JPY")]


@pytest.mark.parametrize(("language", "home"), LANGUAGES_AND_HOMES)
def test_each_kinds_total_equals_the_worth_lines_exactly(
    language: SheetLanguage, home: str
) -> None:
    for holdings in portfolios(home):
        view = view_of(holdings, language, home)
        assert _sheet_kind_totals(view) == _expected_kind_totals(view)


@pytest.mark.parametrize(("language", "home"), LANGUAGES_AND_HOMES)
def test_totals_and_net_worth_equal_the_worth_exactly(language: SheetLanguage, home: str) -> None:
    words = WORDS[language]
    for holdings in portfolios(home):
        view = view_of(holdings, language, home)
        tabs = apply(render_update(view))
        evaluator = Evaluator(tabs, language)
        figures = [
            find(tabs[SUMMARY_TAB], label)
            for label in (
                words.total.format(block=words.assets),
                words.total.format(block=words.debts),
                words.net_worth,
            )
        ]
        sheet = [evaluator.cell(row, column + 1) for row, column in figures]
        assert sheet == [view.worth.owned, view.worth.owed, view.worth.net]


def test_kinds_named_like_patterns_keep_their_own_totals() -> None:
    """SUMIFS would read "Saham*" as a wildcard and ">Saham" as a comparison."""
    holdings = [
        holding(HoldingKind.OTHER, "IDR", amount, name=kind, custom_kind_name=kind)
        for kind, amount in (("Saham", 200), ("Saham*", 100), (">Saham", 400))
    ]
    totals = _sheet_kind_totals(view_of(holdings))
    owned = HoldingSide.OWNED
    assert totals == {("Saham", owned): 200, ("Saham*", owned): 100, (">Saham", owned): 400}
