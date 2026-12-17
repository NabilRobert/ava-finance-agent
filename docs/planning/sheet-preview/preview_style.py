"""The sheet preview's look: a theme's colours, the fonts, the bands and that theme's logo.

The colours are read from the web's own theme table (`THEMES` in
`web/scripts/make_themes.py`), light mode, so the preview never holds a copy. That script
writes CSS when run, so its table is read with `ast` rather than imported. The build reads
the same table through one shared file instead (design, section 2).

The logo is the theme's own mark (`web/public/favicon-<theme>.svg`), as the browser tab
shows it.
"""

import ast
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from io import BytesIO
from pathlib import Path

import resvg_py  # pyright: ignore[reportMissingImports]
from openpyxl.cell.cell import Cell
from openpyxl.drawing.image import Image
from openpyxl.drawing.spreadsheet_drawing import AnchorMarker, TwoCellAnchor
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.utils.units import pixels_to_EMU
from openpyxl.worksheet.worksheet import Worksheet

REPO = Path(__file__).resolve().parents[3]
THEME_TABLE = REPO / "web" / "scripts" / "make_themes.py"
DEFAULT_THEME = "ff4"  # web/src/lib/preferences.ts: DEFAULT_STYLE
LOGO_PIXELS = 88  # fits rows 1 to 3 (72 pt = 96 px) with a small margin
LOGO_MARGIN_PIXELS = 4
TITLE_ROW_POINTS = (34, 22, 16)  # rows 1 to 3: the title, the update time, a note
PIXELS_PER_POINT = 96 / 72
# Column widths are in characters of the body font. Bold capitals run about a fifth wider;
# a long description wraps rather than making the tab wider than a laptop screen.
CAPITALS_WIDTH = 1.2
COLUMN_PADDING = 3
MAX_COLUMN_CHARACTERS = 40
MIN_COLUMN_CHARACTERS = 12  # short columns (Satuan, Harga) still get room for a note mark
PENDING = "FFF2A8"  # a sheet edit waiting for ✅ (A6b); the same in every theme
FONT = "Arial"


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


def _themes_node() -> ast.Dict:
    tree = ast.parse(THEME_TABLE.read_text(encoding="utf-8"))
    for node in tree.body:
        if isinstance(node, ast.Assign) and ast.unparse(node.targets[0]) == "THEMES":
            if isinstance(node.value, ast.Dict):
                return node.value
    raise LookupError(f"THEMES not found in {THEME_TABLE}: has the theme table moved?")


def load_palette(theme: str) -> Palette:
    """One theme's light-mode colours, straight from the web's table."""
    for key, value in zip(_themes_node().keys, _themes_node().values, strict=True):
        if key is None or ast.literal_eval(key) != theme or not isinstance(value, ast.Call):
            continue
        tokens = {word.arg: ast.literal_eval(word.value) for word in value.keywords}
        light = {name: str(pair[0]).lstrip("#").upper() for name, pair in tokens.items()}
        fields = Palette.__dataclass_fields__
        return Palette(**{name: light[name] for name in fields})
    raise LookupError(f"no theme {theme!r} in {THEME_TABLE}")


def fill(colour: str) -> PatternFill:
    return PatternFill("solid", fgColor=colour)


def text(colour: str, *, size: int = 10, bold: bool = False, italic: bool = False) -> Font:
    return Font(name=FONT, size=size, color=colour, bold=bold, italic=italic)


def grid(palette: Palette) -> Border:
    thin = Side(style="thin", color=palette.line)
    return Border(left=thin, right=thin, top=thin, bottom=thin)


def align(cell: Cell, *, is_centred: bool = False, wrap: bool = False) -> None:
    """One rule for every cell so the text lines up: centred top to bottom; column
    titles in the middle, everything else on the left, numbers too (it reads cleaner).
    No indent: Google Sheets has none, so an indented cell and a plain one would sit
    apart."""
    horizontal = "center" if is_centred else "left"
    cell.alignment = Alignment(vertical="center", horizontal=horizontal, wrap_text=wrap)


def band(
    cell: Cell, background: str, colour: str, *, size: int = 10, is_centred: bool = False
) -> None:
    """A header band: a strong fill with light, bold capitals, as in the templates.
    Titles never wrap: one line reads cleaner, and fit_column makes room for them."""
    cell.fill = fill(background)
    cell.font = text(colour, size=size, bold=True)
    align(cell, is_centred=is_centred)


def shown_text(cell: Cell) -> str:
    """Roughly what a cell shows, to size its column: a number as its format prints it."""
    value = cell.value
    if value is None:
        return ""
    if isinstance(value, date):
        return value.strftime("%d %b %Y")
    if not isinstance(value, int | float):
        return str(value)
    return _shown_number(value, cell.number_format)


def _shown_number(value: float, number_format: str) -> str:
    if "%" in number_format:
        return f"{value:.0%}"
    if "USD" in number_format:
        return f"USD {value:,.2f}"
    if '" g"' in number_format:
        return f"{value:,.3f}".rstrip("0").rstrip(".") + " g"
    prefix = "Rp" if '"Rp"' in number_format else ""
    return f"{prefix}{value:,.0f}"


def fit_column(sheet: Worksheet, column: int, header: Cell, entries: Sequence[Cell]) -> None:
    """As wide as its title or its longest entry, between the minimum and the maximum; past
    the maximum, the text wraps. Titles are bold capitals, so they count wider."""
    title_width = len(shown_text(header)) * CAPITALS_WIDTH
    entry_width = max((len(shown_text(entry)) for entry in entries), default=0)
    width = max(title_width, entry_width) + COLUMN_PADDING
    width = min(max(width, MIN_COLUMN_CHARACTERS), MAX_COLUMN_CHARACTERS)
    sheet.column_dimensions[get_column_letter(column)].width = width


def put_logo(sheet: Worksheet, theme: str) -> None:
    """The logo over rows 1 to 3 of column A. The real sheet gets it by copying the
    template's tabs, since the Sheets API can't place a picture (design, section 2).

    Anchored by two corners: Google Sheets and LibreOffice drop a picture anchored by one
    corner only, openpyxl's default, when they open an .xlsx."""
    svg = REPO / "web" / "public" / f"favicon-{theme}.svg"
    png = bytes(resvg_py.svg_to_bytes(svg_path=str(svg), width=256, height=256))
    logo = Image(BytesIO(png))
    margin = pixels_to_EMU(LOGO_MARGIN_PIXELS)
    corner = LOGO_MARGIN_PIXELS + LOGO_PIXELS
    bottom_row, bottom_offset = _row_at(corner)
    logo.anchor = TwoCellAnchor(
        editAs="oneCell",
        _from=AnchorMarker(col=0, colOff=margin, row=0, rowOff=margin),
        to=AnchorMarker(
            col=0, colOff=pixels_to_EMU(corner), row=bottom_row, rowOff=pixels_to_EMU(bottom_offset)
        ),
    )
    sheet.add_image(logo)


def _row_at(pixels_down: int) -> tuple[int, int]:
    """The title row (0-based) a point that far down falls in, and how far into it."""
    top = 0.0
    for index, points in enumerate(TITLE_ROW_POINTS):
        height = points * PIXELS_PER_POINT
        if pixels_down < top + height:
            return index, round(pixels_down - top)
        top += height
    raise ValueError(f"{pixels_down}px is below the title rows: make the logo smaller")


def write_blank_tab(sheet: Worksheet, theme: str) -> None:
    """A template tab: the logo and the title rows' heights only, no values. Yosan clears
    and rewrites every cell anyway, so a template only has to carry what the API can't
    place, and a person never sees made-up rows, even if a write fails."""
    put_logo(sheet, theme)
    for row, points in enumerate(TITLE_ROW_POINTS, start=1):
        sheet.row_dimensions[row].height = points
    sheet.sheet_properties.tabColor = load_palette(theme).brand
    sheet.sheet_view.showGridLines = False


def write_title(sheet: Worksheet, theme: str, title: str, updated: str) -> None:
    """Rows 1 to 3: the logo, a big title and the update time, on the theme's page colour."""
    palette = load_palette(theme)
    put_logo(sheet, theme)
    for row, points in enumerate(TITLE_ROW_POINTS, start=1):
        sheet.row_dimensions[row].height = points
    sheet["B1"] = title
    sheet["B1"].font = text(palette.ink, size=24, bold=True)
    sheet["B1"].alignment = Alignment(vertical="bottom")
    sheet["B2"] = updated
    sheet["B2"].font = text(palette.muted, size=10, italic=True)
    sheet.sheet_properties.tabColor = palette.brand
    sheet.sheet_view.showGridLines = False
