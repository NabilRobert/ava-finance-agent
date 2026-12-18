"""Copying a theme's tabs into a person's sheet (design, section 2): the template carries
the logo, which the Sheets API can't place itself.

Each template spreadsheet has Ringkasan first, Aset & Hutang second, then Catatan and Per
bulan (sheet 2.1), with the logo and no values, as `make_sheet_preview.py <theme>
--template` writes them: made-up rows in a template would show in a person's sheet
whenever a write after the copy failed. A copy lands at the end with Google's "Copy of …"
name; the full write right after it gives each tab its name in the sheet's language and
every cell its value and look.
"""

from dataclasses import dataclass

from ava.sheet.google import SheetsClient, SheetsError, SheetsErrorKind, Tab

SUMMARY_INDEX = 0
HOLDINGS_INDEX = 1
ENTRIES_INDEX = 2  # copied only while the Catatan tabs are on
MONTHLY_INDEX = 3


@dataclass(frozen=True)
class CopiedTabs:
    summary: Tab
    holdings: Tab


async def template_tab(sheets: SheetsClient, template_id: str, index: int) -> Tab:
    """The template's tab at `index` (0 Ringkasan, 1 Aset & Hutang, 2 Catatan, 3 Per bulan).
    A template from before sheet 2.1 has no Catatan tabs: Yosan's setup to fix."""
    template = await sheets.read_spreadsheet(template_id)
    found = next((tab for tab in template.tabs if tab.index == index), None)
    if found is None:
        raise SheetsError(SheetsErrorKind.REJECTED, None, None)
    return found


async def copy_tab_at(sheets: SheetsClient, template_id: str, index: int, sheet_id: str) -> Tab:
    """One template tab copied in: a tab the person deleted, or a Catatan tab switched on."""
    source = await template_tab(sheets, template_id, index)
    return await sheets.copy_tab(template_id, source.tab_id, sheet_id)


async def copy_both(sheets: SheetsClient, template_id: str, sheet_id: str) -> CopiedTabs:
    """Both tabs copied in, Ringkasan first: a new sheet, or a new theme."""
    template = await sheets.read_spreadsheet(template_id)
    by_index = {tab.index: tab for tab in template.tabs}
    summary = await sheets.copy_tab(template_id, by_index[SUMMARY_INDEX].tab_id, sheet_id)
    holdings = await sheets.copy_tab(template_id, by_index[HOLDINGS_INDEX].tab_id, sheet_id)
    return CopiedTabs(summary, holdings)
