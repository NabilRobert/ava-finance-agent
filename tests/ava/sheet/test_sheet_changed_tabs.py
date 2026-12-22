"""Which tabs an update sends (sheet 2.1): each pair hashed apart, so a price refresh sends no
Catatan write and a new entry no Ringkasan write, with the locale always first; and the
Catatan window, this year and last. Pure: no database, no Google."""

from datetime import date

from ava.sheet.changed_tabs import requests_to_send
from ava.sheet.entries_read import months_back_from, window_start
from ava.sheet.google_json import Request
from ava.sheet.render import render_parts
from ava.sheet.render.view import SheetView
from ava.sheet.restored_tabs import RestoredTabs
from tests.ava.sheet.test_sheet_render_entries import ENTRIES_TAB, entries_view, entry_row
from tests.support.sheet_json import value_at

NONE_COPIED = {"holdings_copied": False, "entries_copied": False}


def _hashes(view: SheetView) -> tuple[bytes, bytes | None]:
    drawn, _ = requests_to_send((None, None), RestoredTabs(view, **NONE_COPIED), render_parts)
    return drawn.digest, drawn.entries_digest


def _sent(
    view: SheetView, written: tuple[bytes | None, bytes | None], **copied: bool
) -> list[Request]:
    restored = RestoredTabs(view, **(NONE_COPIED | copied))
    return requests_to_send(written, restored, render_parts)[1]


def _touches_tab(requests: list[Request], tab_id: int) -> bool:
    return f"'sheetId': {tab_id}" in str(requests)


def test_nothing_is_sent_when_both_pairs_hash_as_last_written() -> None:
    view = entries_view([entry_row("Kopi", 1)])
    assert _sent(view, _hashes(view)) == []


def test_a_new_entry_sends_only_the_catatan_tabs_after_the_locale() -> None:
    before = entries_view([entry_row("Kopi", 1)])
    after = entries_view([entry_row("Kopi", 1), entry_row("Teh", 2)])
    sent = _sent(after, _hashes(before))
    assert "updateSpreadsheetProperties" in sent[0]
    assert _touches_tab(sent, ENTRIES_TAB)
    assert not _touches_tab(sent, before.summary_tab_id)


def test_a_holdings_change_sends_no_catatan_write() -> None:
    view = entries_view([entry_row("Kopi", 1)])
    _, entries_digest = _hashes(view)
    sent = _sent(view, (b"older", entries_digest))
    assert _touches_tab(sent, view.summary_tab_id)
    assert not _touches_tab(sent, ENTRIES_TAB)


def test_a_catatan_tab_copied_in_again_is_rewritten_and_protected_once() -> None:
    view = entries_view([entry_row("Kopi", 1)])
    sent = _sent(view, _hashes(view), entries_copied=True)
    protections = [request for request in sent if "addProtectedRange" in request]
    assert _touches_tab(sent, ENTRIES_TAB)
    assert len(protections) == 2
    assert all(
        value_at(request, "addProtectedRange", "protectedRange", "warningOnly")
        for request in protections
    )


def test_a_write_with_the_tabs_unchanged_adds_no_protection() -> None:
    before = entries_view([entry_row("Kopi", 1)])
    sent = _sent(entries_view([entry_row("Teh", 2)]), _hashes(before))
    assert not any("addProtectedRange" in request for request in sent)


def test_the_window_starts_on_1_january_of_last_year() -> None:
    assert window_start(date(2026, 1, 1)) == date(2025, 1, 1)
    assert window_start(date(2026, 12, 31)) == date(2025, 1, 1)


def test_the_months_run_newest_first_back_to_the_windows_start() -> None:
    months = months_back_from(date(2026, 3, 17), date(2025, 1, 1))
    assert months[:4] == [date(2026, 3, 1), date(2026, 2, 1), date(2026, 1, 1), date(2025, 12, 1)]
    assert months[-1] == date(2025, 1, 1)
    assert len(months) == 15
