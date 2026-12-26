"""The Catatan and Per bulan tabs' requests (sheet 2.1, section 2): what each row says, the
amounts in each currency's own units and colours, the monthly formulas spelt for the locale
and holding no words, and the protection. All data made up; nothing here touches a database
or Google."""

from collections.abc import Sequence
from dataclasses import replace
from datetime import date, time

import pytest

from ava.content.chat_tables import ChatChannel
from ava.content.sheet_tables import SheetLanguage, SheetTheme
from ava.metadata.vocabulary import EntryDirection
from ava.sheet.google_json import JsonValue
from ava.sheet.render import render_parts, render_update
from ava.sheet.render.entry_words import ENTRY_WORDS
from ava.sheet.render.holding_rows import FIRST_ROW
from ava.sheet.render.palette import colour, palette_for
from ava.sheet.render.view import EntriesView, EntryRow, SheetView

from ...support.sheet_json import CellValue, int_at, items_at, object_or_empty, text_at, value_at
from .test_sheet_render_grid import apply, text_in, view_of

ENTRIES_TAB, MONTHLY_TAB = 301, 302
AMOUNT, TYPE, RECEIPT, SOURCE = 5, 4, 7, 8


def entry_row(
    name: str,
    amount_minor: int,
    currency: str = "IDR",
    direction: EntryDirection = EntryDirection.SPENDING,
    **changes: object,
) -> EntryRow:
    row = EntryRow(
        occurred_on=date(2026, 12, 14),
        occurred_time=time(8, 30),
        name=name,
        category="Makan",
        direction=direction,
        amount_minor=amount_minor,
        currency=currency,
        has_receipt=False,
        source=ChatChannel.TELEGRAM,
    )
    return replace(row, **changes)


def entries_view(rows: list[EntryRow], language: SheetLanguage = SheetLanguage.ID) -> SheetView:
    currencies = sorted({row.currency for row in rows}, key=lambda code: code != "IDR")
    entries = EntriesView(
        entries_tab_id=ENTRIES_TAB,
        monthly_tab_id=MONTHLY_TAB,
        since=date(2025, 1, 1),
        months=[date(2026, 12, 1), date(2026, 11, 1)],
        currencies=currencies,
        rows=rows,
    )
    return replace(view_of([], language), entries=entries)


def _catatan_row(view: SheetView, index: int) -> dict[int, CellValue]:
    grid = apply(render_update(view))[ENTRIES_TAB]
    return {column: value for (row, column), value in grid.items() if row == FIRST_ROW + index}


def _formulas(view: SheetView) -> list[str]:
    grid = apply(render_update(view))[MONTHLY_TAB]
    return [value["formulaValue"] for value in grid.values() if "formulaValue" in value]


def test_a_row_says_its_type_source_and_receipt_in_the_sheets_language() -> None:
    view = entries_view([entry_row("Kopi", 25_000, has_receipt=True, source=ChatChannel.WEB)])
    row = _catatan_row(view, 0)
    assert row[TYPE] == {"stringValue": "Pengeluaran"}
    assert row[SOURCE] == {"stringValue": "Web"}
    assert row[RECEIPT] == {"stringValue": "✓"}


@pytest.mark.parametrize("language", list(SheetLanguage))
def test_an_entry_saved_from_whatsapp_says_whatsapp(language: SheetLanguage) -> None:
    """Bug 130: a WhatsApp entry had no word, so the whole tab's update failed every retry."""
    view = entries_view([entry_row("Kopi", 25_000, source=ChatChannel.WHATSAPP)], language)
    assert _catatan_row(view, 0)[SOURCE] == {"stringValue": "WhatsApp"}


@pytest.mark.parametrize("language", list(SheetLanguage))
def test_every_channel_has_a_source_word_in_every_language(language: SheetLanguage) -> None:
    assert set(ENTRY_WORDS[language].sources) == set(ChatChannel)


def test_words_missing_a_channel_are_refused_when_made() -> None:
    words = ENTRY_WORDS[SheetLanguage.EN]
    with pytest.raises(ValueError, match="whatsapp"):
        replace(words, sources={ChatChannel.TELEGRAM: "Telegram", ChatChannel.WEB: "Web"})


def test_an_entry_from_before_sources_were_kept_leaves_the_source_blank() -> None:
    row = _catatan_row(entries_view([entry_row("Kopi", 25_000, source=None)]), 0)
    assert SOURCE not in row


def test_an_amount_is_in_its_own_currencys_units() -> None:
    view = entries_view([entry_row("Rent", 123_456, currency="USD"), entry_row("Kopi", 25_000)])
    assert _catatan_row(view, 0)[AMOUNT] == {"numberValue": 1234.56}
    assert _catatan_row(view, 1)[AMOUNT] == {"numberValue": 25000.0}


def test_a_formula_like_name_is_written_as_text() -> None:
    row = _catatan_row(entries_view([entry_row('=IMPORTXML("x")', 1)]), 0)
    assert row[2] == {"stringValue": '=IMPORTXML("x")'}


def test_income_and_spending_amounts_take_their_own_colours() -> None:
    rows = [entry_row("Gaji", 9, direction=EntryDirection.INCOME), entry_row("Kopi", 1)]
    requests = render_update(entries_view(rows))
    colour_writes: list[Sequence[JsonValue]] = []
    for request in requests:
        update = object_or_empty(request, "updateCells")
        fields = text_at(update, "fields") if "fields" in update else ""
        if fields.endswith("foregroundColorStyle"):
            colour_writes.append(items_at(update, "rows"))
    [colours] = colour_writes
    palette = palette_for(SheetTheme.FF4)
    found = [
        value_at(row, "values", 0, "userEnteredFormat", "textFormat", "foregroundColorStyle")
        for row in colours
    ]
    assert found == [colour(palette.brand), colour(palette.link)]


def test_monthly_formulas_use_the_locales_separator_and_name_the_catatan_tab() -> None:
    indonesian = _formulas(entries_view([entry_row("Kopi", 1)]))
    english = _formulas(entries_view([entry_row("Kopi", 1)], SheetLanguage.EN))
    assert indonesian and all(
        ";" in formula and "'Catatan'!" in formula for formula in indonesian if "SUMIFS" in formula
    )
    assert english and all(
        "," in formula and "'Entries'!" in formula for formula in english if "SUMIFS" in formula
    )


def test_no_monthly_formula_holds_a_word() -> None:
    for formula in _formulas(
        entries_view([entry_row("Kopi", 1), entry_row("Gaji", 2, direction=EntryDirection.INCOME)])
    ):
        assert "Pengeluaran" not in formula and "Pemasukan" not in formula and "IDR" not in formula


def test_each_currency_has_its_own_block_home_first() -> None:
    view = entries_view([entry_row("Rent", 100, currency="USD"), entry_row("Kopi", 1)])
    grid = apply(render_update(view))[MONTHLY_TAB]
    headings = [
        text_in(value)
        for value in grid.values()
        if value.get("stringValue", "").startswith("PER BULAN")
    ]
    assert headings == ["PER BULAN (Rp)", "PER BULAN (USD)"]


def test_the_catatan_part_is_empty_while_the_tabs_are_off() -> None:
    parts = render_parts(view_of([]))
    assert parts.entries == []
    assert ENTRIES_TAB not in apply(render_update(view_of([])))


def test_the_catatan_tabs_are_named_in_the_sheets_language() -> None:
    titles = {
        int_at(request, "updateSheetProperties", "properties", "sheetId"): text_at(
            request, "updateSheetProperties", "properties", "title"
        )
        for request in render_update(entries_view([], SheetLanguage.JA))
        if "updateSheetProperties" in request
    }
    assert (titles[ENTRIES_TAB], titles[MONTHLY_TAB]) == ("記録", "月別")
