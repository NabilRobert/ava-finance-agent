"""The tabs as one batchUpdate (design, section 2): everything the next full write sends.

`render_parts(view)` returns the requests in three parts: the spreadsheet's locale, the first
two tabs (Ringkasan and Aset & Hutang), and the Catatan and Per bulan tabs while they are on
(sheet 2.1). Each part names its tabs, clears them and rewrites them, values and formats per
range. The queue hashes the two tab parts apart and sends only the part that changed, the
locale always first (src/ava/sheet/update.py); `render_update` is all of it, in order. Google
applies a batch all or nothing, so a half-written sheet can't happen. The input is a
SheetView; nothing here reads the database or calls Google.

The locale goes first so the formulas after it are read with its argument separator, and
a locale changed by hand in File, Settings is put back. The tabs are renamed before any
formula names one, and a name one of the person's own tabs has is given as "… (Yosan)"
(`SheetView.tab_title`), the formulas naming it the same way.
"""

from dataclasses import dataclass

from ava.sheet.google_json import Request, SheetsJson
from ava.sheet.render.cells import clear
from ava.sheet.render.entries import entries_requests
from ava.sheet.render.entry_words import ENTRY_WORDS
from ava.sheet.render.holding_rows import FIRST_ROW
from ava.sheet.render.holdings import holdings_requests
from ava.sheet.render.monthly import monthly_requests
from ava.sheet.render.palette import colour, palette_for
from ava.sheet.render.summary import summary_requests
from ava.sheet.render.view import EntriesView, SheetView
from ava.sheet.render.words import WORDS

__all__ = ["SheetParts", "SheetView", "protect_entries", "render_parts", "render_update"]

FROZEN_COLUMNS = 2  # Jenis and Nama stay in view while the person scrolls right
ENTRIES_FROZEN_COLUMNS = 1  # Catatan's date
TEMPLATE_ROWS = 1000  # Google's default grid, which the imported template tabs keep
TEMPLATE_COLUMNS = 26  # A to Z; the widest tab uses up to I
PROTECTED_ROWS = 1  # from the header row down: the title rows stay the person's to touch


@dataclass(frozen=True)
class SheetParts:
    locale: Request
    holdings: list[Request]  # Ringkasan and Aset & Hutang
    entries: list[Request]  # Catatan and Per bulan; empty while they are off

    def everything(self) -> list[Request]:
        return [self.locale, *self.holdings, *self.entries]


def _tab_properties(
    tab_id: int, title: str, tab_colour: str, frozen: tuple[int, int], rows_needed: int = 0
) -> Request:
    """The name, colour and frozen rows and columns, and the grid's size at every write: at
    least the template's, more when the rows won't fit. Writing past a tab's last row or
    column fails the whole batch, so a grid the person shrank (empty rows deleted) is put
    back rather than pausing the sheet."""
    frozen_rows, frozen_columns = frozen
    grid: SheetsJson = {
        "hideGridlines": True,
        "frozenRowCount": frozen_rows,
        "rowCount": max(rows_needed, TEMPLATE_ROWS),
        "columnCount": TEMPLATE_COLUMNS,
    }
    fields = (
        "title,tabColorStyle,gridProperties.hideGridlines,gridProperties.frozenRowCount,"
        "gridProperties.rowCount,gridProperties.columnCount"
    )
    if frozen_rows:
        grid["frozenColumnCount"] = frozen_columns
        fields += ",gridProperties.frozenColumnCount"
    properties: SheetsJson = {
        "sheetId": tab_id,
        "title": title,
        "tabColorStyle": colour(tab_colour),
        "gridProperties": grid,
    }
    return {"updateSheetProperties": {"properties": properties, "fields": fields}}


def _holdings_part(view: SheetView) -> list[Request]:
    words = WORDS[view.language]
    palette = palette_for(view.theme)
    rows_needed = FIRST_ROW + len(view.holdings)
    return [
        _tab_properties(
            view.summary_tab_id, view.tab_title(words.summary_tab), palette.brand, (0, 0)
        ),
        _tab_properties(
            view.holdings_tab_id,
            view.tab_title(words.holdings_tab),
            palette.brand,
            (FIRST_ROW, FROZEN_COLUMNS),
            rows_needed,
        ),
        clear(view.summary_tab_id),
        clear(view.holdings_tab_id),
        *holdings_requests(view, words, palette),
        *summary_requests(view, words, palette),
    ]


def _entries_part(view: SheetView, entries: EntriesView) -> list[Request]:
    sheet_words = WORDS[view.language]
    words = ENTRY_WORDS[view.language]
    palette = palette_for(view.theme)
    rows_needed = FIRST_ROW + len(entries.rows)
    return [
        _tab_properties(
            entries.entries_tab_id,
            view.tab_title(words.entries_tab),
            palette.brand,
            (FIRST_ROW, ENTRIES_FROZEN_COLUMNS),
            rows_needed,
        ),
        _tab_properties(
            entries.monthly_tab_id, view.tab_title(words.monthly_tab), palette.brand, (0, 0)
        ),
        clear(entries.entries_tab_id),
        clear(entries.monthly_tab_id),
        *entries_requests(view, entries, sheet_words, palette, words),
        *monthly_requests(view, entries, sheet_words, palette, words),
    ]


def render_parts(view: SheetView) -> SheetParts:
    """Every request of one full write, split so a part that didn't change can stay home."""
    locale: SheetsJson = {"properties": {"locale": WORDS[view.language].locale}, "fields": "locale"}
    entries = [] if view.entries is None else _entries_part(view, view.entries)
    return SheetParts({"updateSpreadsheetProperties": locale}, _holdings_part(view), entries)


def render_update(view: SheetView) -> list[Request]:
    """Every request of one full write of every tab, in the order Google must apply them."""
    return render_parts(view).everything()


def protect_entries(view: SheetView) -> list[Request]:
    """Google's warning-only protection on the Catatan tabs, from the header down: editing
    asks first (section 2). Added once, when the tabs are copied in: a protection outlives
    every clear, so adding it at each write would pile them up."""
    if view.entries is None:
        return []
    words = ENTRY_WORDS[view.language]
    tab_ids = (view.entries.entries_tab_id, view.entries.monthly_tab_id)
    return [
        {
            "addProtectedRange": {
                "protectedRange": {
                    "range": {"sheetId": tab_id, "startRowIndex": FIRST_ROW - PROTECTED_ROWS},
                    "description": words.protection,
                    "warningOnly": True,
                }
            }
        }
        for tab_id in tab_ids
    ]
