"""The sheet's Liquid figure is the Assets page's: both ask worth.is_liquid (D95, D103), so a
switched holding, a switched built-in kind, a liquid kind of the person's own and bonds
count the same way in each. A kind whose holdings answer differently gets a row under each
heading, through the holdings' hidden column Q, written on every rewrite."""

import uuid
from collections.abc import Iterator
from decimal import Decimal

from ava.content.sheet_tables import SheetLanguage
from ava.holdings.worth import Holding
from ava.metadata.vocabulary import HoldingKind
from ava.sheet.google_json import JsonValue
from ava.sheet.render import render_update
from ava.sheet.render.holding_rows import FIRST_ROW, LIQUID_GROUP
from ava.sheet.render.words import WORDS

from .test_sheet_render_grid import (
    HOLDINGS_TAB,
    SUMMARY_TAB,
    Evaluator,
    Grid,
    apply,
    find,
    holding,
    text_in,
    view_of,
)

ID_WORDS = WORDS[SheetLanguage.ID]

SAVINGS = holding(HoldingKind.SAVINGS, "IDR", 100)  # liquid by default
PROPERTY_SWITCHED_ON = holding(HoldingKind.PROPERTY, "IDR", 300, is_kind_liquid=True)
SHARES = holding(
    HoldingKind.OTHER,
    "IDR",
    200,
    name="BBCA",
    custom_kind_id=uuid.uuid4(),
    custom_kind_name="Saham",
    is_kind_liquid=True,
)
BONDS = holding(HoldingKind.BONDS, "IDR", 100)  # liquid by default
E_WALLET_SWITCHED_OFF = holding(HoldingKind.E_WALLET, "IDR", 300, is_liquid_chosen=False)
HELD = [SAVINGS, PROPERTY_SWITCHED_ON, SHARES, BONDS, E_WALLET_SWITCHED_OFF]


def _liquid_share(holdings: list[Holding]) -> Decimal:
    tabs = apply(render_update(view_of(holdings)))
    row, column = find(tabs[SUMMARY_TAB], ID_WORDS.liquid_share)
    return Evaluator(tabs, SheetLanguage.ID).cell(row, column + 1)


def test_the_sheets_liquid_share_is_the_assets_pages() -> None:
    worth = view_of(HELD).worth
    assert worth.liquid == 700  # savings, the switched property, Saham and bonds
    assert _liquid_share(HELD) == Decimal(worth.liquid) / Decimal(worth.owned)


def test_the_note_names_the_kinds_liquid_for_this_person() -> None:
    tabs = apply(render_update(view_of(HELD)))
    note = next(
        text_in(value)
        for value in tabs[SUMMARY_TAB].values()
        if "stringValue" in value and value["stringValue"].endswith("bukan saran.")
    )
    assert note == "Likuid: Tabungan, Obligasi, Properti, Saham. Angka saja, bukan saran."


def test_the_note_names_no_kinds_when_nothing_held_is_liquid() -> None:
    tabs = apply(render_update(view_of([holding(HoldingKind.VEHICLE, "IDR", 5)])))
    texts = [value.get("stringValue") for value in tabs[SUMMARY_TAB].values()]
    assert ID_WORDS.figures_only_plain in texts


ROW_KEY = 15  # P: A6b's row key, which this change must leave alone
HOUSE = holding(HoldingKind.PROPERTY, "IDR", 600, name="Rumah")
FLAT_TO_SELL = holding(HoldingKind.PROPERTY, "IDR", 250, name="Apartemen", is_liquid_chosen=True)
LAND = holding(HoldingKind.PROPERTY, "IDR", 150, name="Tanah")
MIXED = [SAVINGS, HOUSE, FLAT_TO_SELL, LAND]


def _kind_rows(tabs: dict[int, Grid], kind: str) -> list[tuple[str, Decimal]]:
    """Each summary row of the kind, as (the group heading over it, its value)."""
    summary, evaluate = tabs[SUMMARY_TAB], Evaluator(tabs, SheetLanguage.ID)
    groups = {
        find(summary, ID_WORDS.liquid)[0]: "liquid",
        find(summary, ID_WORDS.non_liquid)[0]: "not",
    }
    rows: list[tuple[str, Decimal]] = []
    for (row, column), value in sorted(summary.items()):
        if value.get("stringValue") == kind and column == 1:
            heading = max(at for at in groups if at < row)
            rows.append((groups[heading], evaluate.cell(row, column + 1)))
    return rows


def test_a_kind_split_by_its_holdings_answers_has_a_row_under_each_heading() -> None:
    worth = view_of(MIXED).worth
    tabs = apply(render_update(view_of(MIXED)))
    assert _kind_rows(tabs, "Properti") == [("liquid", Decimal(250)), ("not", Decimal(750))]
    assert _liquid_share(MIXED) == Decimal(worth.liquid) / Decimal(worth.owned)


def test_a_rewrite_fills_column_q_on_a_sheet_drawn_before_it() -> None:
    older_holdings: Grid = {(FIRST_ROW, 0): {"stringValue": "Properti"}}
    older: dict[int, Grid] = {HOLDINGS_TAB: older_holdings, SUMMARY_TAB: {}}
    tabs = apply(render_update(view_of(MIXED)), older)  # an older sheet: no Q yet
    words = [text_in(tabs[HOLDINGS_TAB][(FIRST_ROW + index, LIQUID_GROUP)]) for index in range(4)]
    # In the tab's order: Tabungan, then Properti by name, Apartemen set liquid on its own.
    assert words == ["LIKUID", "LIKUID", "NON-LIKUID", "NON-LIKUID"]


def _sheet_ids(part: JsonValue) -> Iterator[int]:
    if isinstance(part, dict):
        for key, value in part.items():
            if key == "sheetId" and isinstance(value, int):
                yield value
            else:
                yield from _sheet_ids(value)
    elif isinstance(part, list):
        for item in part:
            yield from _sheet_ids(item)


def test_the_new_column_leaves_the_row_key_and_the_entries_tabs_alone() -> None:
    requests = render_update(view_of(MIXED))
    tabs = apply(requests)
    assert not [key for key in tabs[HOLDINGS_TAB] if key[1] == ROW_KEY]
    assert set(_sheet_ids(list(requests))) == {SUMMARY_TAB, HOLDINGS_TAB}
