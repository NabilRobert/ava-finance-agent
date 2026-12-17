"""A fake Google Sheets for the sheet's tests (A6a): spreadsheets in memory, each shared as
Editor, Viewer or not at all, with Google's errors on demand and a log of every call.

It keeps what Yosan's checks read (the tabs, the locale, the values a person typed) and
records each batchUpdate's requests without applying them: the render tests read the
requests themselves. Nothing here talks to Google.
"""

import itertools
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from ava.sheet.google import SheetsError, SheetsErrorKind, Spreadsheet, Tab

SERVICE_ACCOUNT = "yosan-sheets-dev@yosan-sheets.iam.gserviceaccount.com"
EDITOR = "editor"
VIEWER = "viewer"
TEMPLATE_ID = "template-ff4-0123456789abcdef"
# Index 0 to 3, as sheet/templates.py expects; a connected sheet starts with the first two.
TEMPLATE_TABS = ("Ringkasan", "Aset & Hutang", "Catatan", "Per bulan")
CONNECTED_TABS = TEMPLATE_TABS[:2]

type Clock = Callable[[], float]


@dataclass
class FakeSpreadsheet:
    tabs: list[Tab]
    locale: str = "en_US"
    shared_as: str | None = EDITOR  # EDITOR, VIEWER, or None: not shared with Yosan
    values: dict[str, list[list[object]]] = field(default_factory=lambda: {})  # by tab title
    batches: list[list[dict[str, Any]]] = field(default_factory=lambda: [])


@dataclass(frozen=True)
class Call:
    at: float
    method: str
    sheet_id: str


class FakeSheets:
    def __init__(self, clock: Clock | None = None) -> None:
        self.sheets: dict[str, FakeSpreadsheet] = {}
        self.calls: list[Call] = []
        self._failures: list[SheetsErrorKind] = []
        self._failures_by_method: dict[str, SheetsErrorKind] = {}
        self._tab_ids = itertools.count(1000)
        self._clock = clock or (lambda: 0.0)

    @property
    def address(self) -> str:
        return SERVICE_ACCOUNT

    def add_sheet(
        self,
        sheet_id: str,
        *,
        a1: object = None,
        tab_titles: tuple[str, ...] = ("Sheet1",),
        shared_as: str | None = EDITOR,
        locale: str = "en_US",
    ) -> FakeSpreadsheet:
        """A spreadsheet as a person made it: its tabs, and A1 of the first one if typed."""
        tabs = [Tab(next(self._tab_ids), title, index) for index, title in enumerate(tab_titles)]
        sheet = FakeSpreadsheet(tabs, locale, shared_as)
        if a1 is not None:
            sheet.values[tab_titles[0]] = [[a1]]
        self.sheets[sheet_id] = sheet
        return sheet

    def add_template(self, sheet_id: str = TEMPLATE_ID) -> FakeSpreadsheet:
        """A theme's template spreadsheet, shared with Yosan: its four tabs in order."""
        return self.add_sheet(sheet_id, tab_titles=TEMPLATE_TABS)

    def fail_next(self, *kinds: SheetsErrorKind) -> None:
        """The next calls fail with these, in order, before any other check."""
        self._failures.extend(kinds)

    def fail_on(self, method: str, kind: SheetsErrorKind) -> None:
        """The next call of this method ("batch_update", …) fails with this, once."""
        self._failures_by_method[method] = kind

    def writes(self) -> list[Call]:
        return [call for call in self.calls if call.method in ("copy_tab", "batch_update")]

    async def read_spreadsheet(self, sheet_id: str) -> Spreadsheet:
        sheet = self._open(sheet_id, "read_spreadsheet", needs_edit=False)
        return Spreadsheet(list(sheet.tabs), sheet.locale)

    async def read_values(self, sheet_id: str, cell_range: str) -> list[list[object]]:
        sheet = self._open(sheet_id, "read_values", needs_edit=False)
        title = cell_range.split("!")[0].strip("'")
        return [list(row) for row in sheet.values.get(title, [])]

    async def copy_tab(self, from_sheet_id: str, tab_id: int, to_sheet_id: str) -> Tab:
        source = self._open(from_sheet_id, "copy_tab", needs_edit=False)
        target = self._open(to_sheet_id, "copy_tab", needs_edit=True)
        title = next(tab.title for tab in source.tabs if tab.tab_id == tab_id)
        copied = Tab(next(self._tab_ids), f"Copy of {title}", len(target.tabs))
        target.tabs.append(copied)
        return copied

    async def batch_update(self, sheet_id: str, requests: list[dict[str, Any]]) -> None:
        sheet = self._open(sheet_id, "batch_update", needs_edit=True)
        sheet.batches.append(requests)
        deleted = {
            request["deleteSheet"]["sheetId"] for request in requests if "deleteSheet" in request
        }
        sheet.tabs = [tab for tab in sheet.tabs if tab.tab_id not in deleted]

    def _open(self, sheet_id: str, method: str, *, needs_edit: bool) -> FakeSpreadsheet:
        self.calls.append(Call(self._clock(), method, sheet_id))
        if self._failures:
            raise SheetsError(self._failures.pop(0), None, None)
        if method in self._failures_by_method:
            raise SheetsError(self._failures_by_method.pop(method), None, None)
        sheet = self.sheets.get(sheet_id)
        if sheet is None or sheet.shared_as is None:
            raise SheetsError(SheetsErrorKind.NOT_FOUND, 404, None)
        if needs_edit and sheet.shared_as != EDITOR:
            raise SheetsError(SheetsErrorKind.FORBIDDEN, 403, None)
        return sheet
