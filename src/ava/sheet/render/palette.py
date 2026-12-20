"""The person's theme colours for the sheet, light mode (design, section 2).

They come from the web's one theme table: web/scripts/make_themes.py writes
sheet_colours.json beside this file whenever the themes are regenerated, so the sheet never
holds its own copy. Google Sheets wants each channel as a fraction from 0 to 1.
"""

import json
from dataclasses import dataclass, fields
from functools import cache
from pathlib import Path

from ava.content.sheet_tables import SheetTheme
from ava.sheet.google_json import SheetsJson

COLOURS_FILE = Path(__file__).with_name("sheet_colours.json")
CHANNEL_MAX = 255
CHANNEL_DIGITS = 4  # enough to land on the same 8-bit value, and keeps the payload short


@dataclass(frozen=True)
class Palette:
    """The theme tokens the sheet uses, as six-digit hex without '#'."""

    page: str
    card: str
    sunk: str
    line: str
    ink: str
    muted: str
    brand: str
    ledge: str
    on_brand: str
    on_brand_muted: str
    accent: str
    on_accent: str
    link: str  # the accent, dark enough for text on light cells


@cache
def palette_for(theme: SheetTheme) -> Palette:
    table = json.loads(COLOURS_FILE.read_text(encoding="utf-8"))
    tokens = table[theme.value]
    return Palette(**{field.name: tokens[field.name] for field in fields(Palette)})


def colour(hex_colour: str) -> SheetsJson:
    """A Sheets ColorStyle for a six-digit hex colour."""
    channels = [int(hex_colour[start : start + 2], 16) for start in (0, 2, 4)]
    red, green, blue = (round(channel / CHANNEL_MAX, CHANNEL_DIGITS) for channel in channels)
    return {"rgbColor": {"red": red, "green": green, "blue": blue}}
