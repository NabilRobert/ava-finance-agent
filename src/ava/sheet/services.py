"""What the sheet needs from Yosan's settings: the Google client and each theme's template.

Built once at start-up (src/ava/api/app.py). With no key file the sheet is off: there are no
services, the routes say so, and the queue's loop doesn't start (design, section 4).
"""

from collections.abc import Mapping
from dataclasses import dataclass

from ava.content.sheet_tables import SheetTheme
from ava.settings import AvaSettings
from ava.sheet.google import GoogleSheets, SheetsClient

KEY_FILE_MISSING = "GOOGLE_SHEETS_KEY_FILE is not set: see docs/deploy.md, Google Sheet"


@dataclass(frozen=True)
class SheetServices:
    sheets: SheetsClient
    templates: Mapping[SheetTheme, str]  # each theme's template spreadsheet id
    master_key: bytes  # wraps each person's data key, which seals their sheet's id


def template_ids(settings: AvaSettings) -> dict[SheetTheme, str]:
    """The themes whose template is set; a theme without one can't be built (a 400 to fix)."""
    found = {
        SheetTheme.MOT: settings.sheet_template_mot,
        SheetTheme.DUN: settings.sheet_template_dun,
        SheetTheme.DDO: settings.sheet_template_ddo,
        SheetTheme.FF4: settings.sheet_template_ff4,
    }
    return {theme: sheet_id for theme, sheet_id in found.items() if sheet_id}


def sheet_services(settings: AvaSettings) -> SheetServices | None:
    """None when no key file is set: Yosan runs without the sheet."""
    if settings.google_sheets_key_file is None:
        return None
    return SheetServices(
        GoogleSheets(settings.google_sheets_key_file),
        template_ids(settings),
        settings.master_key_bytes(),
    )
