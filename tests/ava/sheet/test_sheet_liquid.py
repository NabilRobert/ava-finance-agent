"""The sheet's Liquid figure is the Assets page's: both ask worth.is_liquid (D95, D103), so a
switched holding, a switched built-in kind, a liquid kind of the person's own and bonds
count the same way in each."""

import uuid
from decimal import Decimal

from ava.content.sheet_tables import SheetLanguage
from ava.holdings.worth import Holding
from ava.metadata.vocabulary import HoldingKind
from ava.sheet.render import render_update
from ava.sheet.render.words import WORDS

from .test_sheet_render_grid import SUMMARY_TAB, Evaluator, apply, find, holding, text_in, view_of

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
