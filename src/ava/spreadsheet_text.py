"""Text that is safe to open in a spreadsheet (after the tracker's `tracker/ledger/export.py`):
a name that starts like a formula gets a quote first, since names are typed by people.
Used by every CSV in the export (src/ava/exports.py, src/ava/holdings_export.py)."""

from typing import Final

FORMULA_STARTS: Final = ("=", "+", "-", "@", "\t", "\r")  # a spreadsheet runs these as formulas


def safe_for_spreadsheets(text: str) -> str:
    return f"'{text}" if text.startswith(FORMULA_STARTS) else text
