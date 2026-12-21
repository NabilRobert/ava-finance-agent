"""What the tabs are drawn from: one person's holdings, their worth today (D54), their
entries when the Catatan tabs are on, and the sheet's own language and theme. Built by
src/ava/sheet/drawing.py.
"""

from dataclasses import dataclass
from datetime import date, datetime, time

from ava.content.chat_tables import ChatChannel
from ava.content.sheet_tables import SheetLanguage, SheetTheme
from ava.holdings.worth import Holding, Worth
from ava.metadata.vocabulary import EntryDirection

# A Catatan tab switched on but not copied in yet (a new switch, or a new sheet after Ganti
# sheet): no real tab has this id, so the update copies one in from the template.
NOT_COPIED = -1


OWN_TITLE = "{name} (Yosan)"  # Yosan's tab beside one of the person's with its name


@dataclass(frozen=True)
class EntryRow:
    """One personal entry, as the Catatan tab shows it."""

    occurred_on: date
    occurred_time: time | None  # empty on older entries (migration 0028)
    name: str
    category: str | None
    direction: EntryDirection
    amount_minor: int
    currency: str
    has_receipt: bool
    source: ChatChannel | None  # empty on entries saved before D63


@dataclass(frozen=True)
class EntriesView:
    """The Catatan and Per bulan tabs: this year's and last year's entries, newest first."""

    entries_tab_id: int
    monthly_tab_id: int
    since: date  # 1 January of last year, in the person's time zone
    months: list[date]  # the first of each month in the window, newest first
    currencies: list[str]  # those with entries in the window, home first (D39)
    rows: list[EntryRow]


@dataclass(frozen=True)
class SheetView:
    language: SheetLanguage  # the sheet's own, not Yosan's (design, section 2)
    theme: SheetTheme
    home: str  # the home currency's code (D39)
    time_zone: str  # the person's IANA zone, for "Diperbarui oleh Yosan" (D43)
    updated_at: datetime  # aware
    worth: Worth  # today in the person's zone: the lines that count, and the totals
    holdings: list[Holding]  # every holding, closed ones included (AS8)
    summary_tab_id: int
    holdings_tab_id: int
    entries: EntriesView | None = None  # None while the Catatan tabs are off
    # The titles of the person's own tabs, read just before the write (restored_tabs.py).
    taken_titles: frozenset[str] = frozenset()

    def tab_title(self, name: str) -> str:
        """`name`, or "name (Yosan)" when one of the person's own tabs has it: Google refuses
        two tabs with one title, in any case, and would fail the whole write."""
        taken = {title.casefold() for title in self.taken_titles}
        title, number = name, 1
        while title.casefold() in taken:
            title = OWN_TITLE.format(name=name) if number == 1 else f"{name} (Yosan {number})"
            number += 1
        return title
