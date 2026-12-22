"""A fake Google Sheets for the sheet's tests (A6a): spreadsheets in memory, each shared as
Editor, Viewer or not at all, with Google's errors on demand and a log of every call.

It keeps what Yosan's checks read (the tabs, the locale, the values a person typed) and
records each batchUpdate's requests; the render tests read the requests themselves. Of what a
batch does, it applies only what Google checks, and refuses the whole batch (400, REJECTED)
as Google does: a request naming a tab that isn't there, two tabs given one title, or a
write past a tab's last row. Nothing here talks to Google.
"""

import itertools
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field

from ava.sheet.google import SheetsError, SheetsErrorKind, Spreadsheet, Tab
from ava.sheet.google_json import JsonValue, Request
from tests.support.sheet_json import int_at, items_or_empty, object_at, object_or_empty, text_at

SERVICE_ACCOUNT = "yosan-sheets-dev@yosan-sheets.iam.gserviceaccount.com"
EDITOR = "editor"
VIEWER = "viewer"
TEMPLATE_ID = "template-ff4-0123456789abcdef"
# Index 0 to 3, as sheet/templates.py expects; a connected sheet starts with the first two.
TEMPLATE_TABS = ("Ringkasan", "Aset & Hutang", "Catatan", "Per bulan")
CONNECTED_TABS = TEMPLATE_TABS[:2]
GRID_ROWS = 1000  # a new tab's rows, in Google as in the templates
BAD_REQUEST = 400

type Clock = Callable[[], float]


@dataclass
class FakeSpreadsheet:
    tabs: list[Tab]
    locale: str = "en_US"
    shared_as: str | None = EDITOR  # EDITOR, VIEWER, or None: not shared with Yosan
    values: dict[str, list[list[object]]] = field(default_factory=lambda: {})  # by tab title
    batches: list[Sequence[Request]] = field(default_factory=lambda: [])
    row_counts: dict[int, int] = field(default_factory=lambda: {})  # by tab id; GRID_ROWS if not

    def rows_of(self, tab_id: int) -> int:
        return self.row_counts.get(tab_id, GRID_ROWS)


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

    async def batch_update(self, sheet_id: str, requests: Sequence[Request]) -> None:
        sheet = self._open(sheet_id, "batch_update", needs_edit=True)
        tabs, row_counts = _applied(sheet, requests)  # raises before anything changes
        sheet.batches.append(requests)
        sheet.tabs, sheet.row_counts = tabs, row_counts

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


def _refused() -> SheetsError:
    return SheetsError(SheetsErrorKind.REJECTED, BAD_REQUEST, None)


def _tab_rows_named(value: JsonValue) -> list[tuple[int, int | None]]:
    """Every (tab id, last row reached or None) a request names, however deep."""
    found: list[tuple[int, int | None]] = []
    if isinstance(value, dict):
        tab_id, end = value.get("sheetId"), value.get("endRowIndex")
        if isinstance(tab_id, int):
            found.append((tab_id, end if isinstance(end, int) else None))
        for inner in value.values():
            found += _tab_rows_named(inner)
    elif isinstance(value, list):
        for inner in value:
            found += _tab_rows_named(inner)
    return found


def _cells_reach(request: Request) -> list[tuple[int, int | None]]:
    cells = object_or_empty(request, "updateCells")
    if "start" not in cells:
        return []
    start = object_at(cells, "start")
    first_row = int_at(start, "rowIndex") if "rowIndex" in start else 0
    return [(int_at(start, "sheetId"), first_row + len(items_or_empty(cells, "rows")))]


def _applied(
    sheet: FakeSpreadsheet, requests: Sequence[Request]
) -> tuple[list[Tab], dict[int, int]]:
    """The tabs and grids after the batch, request by request, as Google applies it."""
    tabs = {tab.tab_id: tab for tab in sheet.tabs}
    rows = {tab_id: sheet.rows_of(tab_id) for tab_id in tabs}
    for request in requests:
        if "deleteSheet" in request:
            tabs.pop(int_at(request, "deleteSheet", "sheetId"), None)
            continue
        for tab_id, end in _tab_rows_named(request) + _cells_reach(request):
            if tab_id not in tabs:
                raise _refused()  # "No grid with id"
            if end is not None and end > rows[tab_id] and "updateSheetProperties" not in request:
                raise _refused()  # "exceeds grid limits"
        changed = object_or_empty(request, "updateSheetProperties", "properties")
        if "sheetId" in changed:
            _change_tab(tabs, rows, changed)
    return sorted(tabs.values(), key=lambda tab: tab.index), rows


def _change_tab(
    tabs: dict[int, Tab], rows: dict[int, int], changed: Mapping[str, JsonValue]
) -> None:
    """An updateSheetProperties request's properties applied: which tab, its new title and
    its grid's new row count, each kept as it was when the request leaves it out."""
    tab = tabs[int_at(changed, "sheetId")]
    title = text_at(changed, "title") if "title" in changed else tab.title
    others = {other.title.casefold() for other in tabs.values() if other.tab_id != tab.tab_id}
    if title.casefold() in others:
        raise _refused()  # "A sheet with the name … already exists"
    tabs[tab.tab_id] = Tab(tab.tab_id, title, tab.index)
    grid = object_or_empty(changed, "gridProperties")
    rows[tab.tab_id] = int_at(grid, "rowCount") if "rowCount" in grid else rows[tab.tab_id]
