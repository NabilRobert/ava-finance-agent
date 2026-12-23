"""The sign-in code email's look in each of the web's four themes (D96).

The page sends the theme its browser shows (`web/src/lib/preferences.ts: Style`), as it
sends its language, and the email takes that theme's colours and logo. The colours and
fonts are `email_themes.json`, which `web/scripts/make_themes.py` writes from the themes'
own table, so the email never keeps a copy of a colour. Each theme's logo is
`email_logo_<theme>.png`, drawn from the same file by `scripts/render_email_logo.py`.

The four names are the sheet's `SheetTheme`, the one list Ava already keeps of the web's
themes. A name Ava doesn't know (a theme newer than this code, or anything typed) gets the
web's default theme rather than an error: the email still goes.
"""

import struct
from importlib import resources

from pydantic import BaseModel, ConfigDict, TypeAdapter

from ava.content.sheet_tables import DEFAULT_THEME, SheetTheme

MAX_THEME_TYPED = 16  # longer than any theme's name; theme_named does the real check
LOGO_SCALE = 3  # device pixels per CSS pixel in each logo PNG (render_email_logo.py: SCALE)
PNG_SIZE_AT = 16  # a PNG's width and height are the 4-byte numbers after its IHDR tag


class EmailTheme(BaseModel):
    """One theme's light-mode look in the email; the file's logo and wordmark fields are for
    the logo script, so they're ignored here."""

    model_config = ConfigDict(extra="ignore", frozen=True)

    page: str  # behind the card: the theme's sunk colour
    card: str
    line: str
    ink: str
    muted: str
    highlight: str  # behind the headline's phrase and the code: the theme's gold tint
    display_font: str  # the theme's headline face, named first and never relied on


THEMES = TypeAdapter(dict[SheetTheme, EmailTheme]).validate_json(
    resources.files("ava.signin").joinpath("email_themes.json").read_bytes()
)


def theme_named(name: str) -> SheetTheme:
    """The theme called `name`, or the web's default theme for a name Ava doesn't know."""
    try:
        return SheetTheme(name)
    except ValueError:
        return DEFAULT_THEME


def logo_png(theme: SheetTheme) -> bytes:
    """The theme's logo PNG, shipped inside the package."""
    return resources.files("ava.signin").joinpath(f"email_logo_{theme}.png").read_bytes()


def logo_size(theme: SheetTheme) -> tuple[int, int]:
    """The logo's width and height in CSS pixels, read from its PNG header: each theme's
    wordmark is a different width."""
    width, height = struct.unpack(">II", logo_png(theme)[PNG_SIZE_AT : PNG_SIZE_AT + 8])
    return width // LOGO_SCALE, height // LOGO_SCALE
