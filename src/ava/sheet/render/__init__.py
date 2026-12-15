"""The two tabs as one batchUpdate (design, section 2): everything the next full write sends.

`render_update(view)` returns the requests, in order: the spreadsheet's locale, each tab's
name in the sheet's language, then both tabs cleared and rewritten, values and formats per
range. Google applies a batch all or nothing, so a half-written sheet can't happen. The
input is a SheetView; nothing here reads the database or calls Google.

The locale goes first so the formulas after it are read with its argument separator, and
a locale changed by hand in File, Settings is put back. The tabs are renamed before any
formula names one.
"""

from typing import Any

from ava.sheet.render.cells import Request, clear
from ava.sheet.render.holding_rows import FIRST_ROW
from ava.sheet.render.holdings import holdings_requests
from ava.sheet.render.palette import colour, palette_for
from ava.sheet.render.summary import summary_requests
from ava.sheet.render.view import SheetView
from ava.sheet.render.words import WORDS

__all__ = ["SheetView", "render_update"]

FROZEN_COLUMNS = 2  # Jenis and Nama stay in view while the person scrolls right
TEMPLATE_ROWS = 1000  # Google's default grid, which the imported template tabs keep


def _tab_properties(
    tab_id: int, title: str, tab_colour: str, frozen_rows: int, rows_needed: int = 0
) -> Request:
    """The name, colour and frozen panes; the grid grown first when the rows won't fit,
    since writing past a tab's last row fails the whole batch."""
    grid: dict[str, Any] = {"hideGridlines": True, "frozenRowCount": frozen_rows}
    fields = "title,tabColorStyle,gridProperties.hideGridlines,gridProperties.frozenRowCount"
    if frozen_rows:
        grid["frozenColumnCount"] = FROZEN_COLUMNS
        fields += ",gridProperties.frozenColumnCount"
    if rows_needed > TEMPLATE_ROWS:
        grid["rowCount"] = rows_needed
        fields += ",gridProperties.rowCount"
    properties: dict[str, Any] = {
        "sheetId": tab_id,
        "title": title,
        "tabColorStyle": colour(tab_colour),
        "gridProperties": grid,
    }
    return {"updateSheetProperties": {"properties": properties, "fields": fields}}


def render_update(view: SheetView) -> list[dict[str, Any]]:
    """Every request of one full write of both tabs, in the order Google must apply them."""
    words = WORDS[view.language]
    palette = palette_for(view.theme)
    locale = {"properties": {"locale": words.locale}, "fields": "locale"}
    rows_needed = FIRST_ROW + len(view.holdings)
    return [
        {"updateSpreadsheetProperties": locale},
        _tab_properties(view.summary_tab_id, words.summary_tab, palette.brand, 0),
        _tab_properties(
            view.holdings_tab_id, words.holdings_tab, palette.brand, FIRST_ROW, rows_needed
        ),
        clear(view.summary_tab_id),
        clear(view.holdings_tab_id),
        *holdings_requests(view, words, palette),
        *summary_requests(view, words, palette),
    ]
