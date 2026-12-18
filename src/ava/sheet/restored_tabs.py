"""Yosan's tabs copied in again before an update (design, section 3): one the person deleted,
or a Catatan tab switched on but not copied in yet (sheet 2.1: a new switch, or a new sheet
after Ganti sheet). Each comes from the theme's template, which carries the logo.

A tab copied in is blank but for the logo; the update right after it fills it, and records
its id before writing so a failed write leaves no stray copy (src/ava/sheet/update.py).
The sheet's tabs are read here anyway, so the titles of the person's own tabs are noted for
the render: Yosan's tabs never take one of them (SheetView.tab_title).
"""

from dataclasses import dataclass, replace

from ava.sheet.google import SheetsClient, SheetsError, SheetsErrorKind
from ava.sheet.render.view import SheetView
from ava.sheet.templates import (
    ENTRIES_INDEX,
    HOLDINGS_INDEX,
    MONTHLY_INDEX,
    SUMMARY_INDEX,
    copy_tab_at,
)


@dataclass(frozen=True)
class RestoredTabs:
    view: SheetView  # with the ids of the tabs actually there now
    holdings_copied: bool  # Ringkasan or Aset & Hutang
    entries_copied: bool  # Catatan or Per bulan

    @property
    def any_copied(self) -> bool:
        return self.holdings_copied or self.entries_copied


def our_tabs(view: SheetView) -> list[tuple[int, int]]:
    """Each of Yosan's tabs the view draws, as (its index in the template, its id here)."""
    tabs = [(SUMMARY_INDEX, view.summary_tab_id), (HOLDINGS_INDEX, view.holdings_tab_id)]
    if view.entries is not None:
        tabs.append((ENTRIES_INDEX, view.entries.entries_tab_id))
        tabs.append((MONTHLY_INDEX, view.entries.monthly_tab_id))
    return tabs


def _with_tab(view: SheetView, index: int, tab_id: int) -> SheetView:
    if index == SUMMARY_INDEX:
        return replace(view, summary_tab_id=tab_id)
    if index == HOLDINGS_INDEX:
        return replace(view, holdings_tab_id=tab_id)
    entries = view.entries
    assert entries is not None  # our_tabs lists the Catatan tabs only with entries
    if index == ENTRIES_INDEX:
        return replace(view, entries=replace(entries, entries_tab_id=tab_id))
    return replace(view, entries=replace(entries, monthly_tab_id=tab_id))


async def restore_tabs(
    sheets: SheetsClient, sheet_id: str, template_id: str | None, view: SheetView
) -> RestoredTabs:
    """The view with a fresh copy of each of Yosan's tabs that isn't in the sheet, and the
    titles of the person's own tabs, which Yosan's mustn't take."""
    tabs = (await sheets.read_spreadsheet(sheet_id)).tabs
    present = {tab.tab_id for tab in tabs}
    ours = {tab_id for _, tab_id in our_tabs(view)}
    taken = frozenset(tab.title for tab in tabs if tab.tab_id not in ours)
    view = replace(view, taken_titles=taken)
    copied: set[int] = set()
    for index, tab_id in our_tabs(view):
        if tab_id in present:
            continue
        if template_id is None:  # a theme with no template set: Yosan's to fix
            raise SheetsError(SheetsErrorKind.REJECTED, None, None)
        new_tab = await copy_tab_at(sheets, template_id, index, sheet_id)
        view = _with_tab(view, index, new_tab.tab_id)
        copied.add(index)
    return RestoredTabs(
        view,
        holdings_copied=bool(copied & {SUMMARY_INDEX, HOLDINGS_INDEX}),
        entries_copied=bool(copied & {ENTRIES_INDEX, MONTHLY_INDEX}),
    )
