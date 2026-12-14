"""The sheet preview's look: a theme's colours, the fonts, the bands and that theme's logo.

The colours are read from the web's own theme table (`THEMES` in
`web/scripts/make_themes.py`), light mode, so the preview never holds a copy. That script
writes CSS when run, so its table is read with `ast` rather than imported. The build reads
the same table through one shared file instead (design, section 2).

The logo is the theme's own mark (`web/public/favicon-<theme>.svg`), as the browser tab
shows it.
"""

import ast
from dataclasses import dataclass
from io import BytesIO
from pathlib import Path

import resvg_py  # pyright: ignore[reportMissingImports]
from openpyxl.cell.cell import Cell
from openpyxl.drawing.image import Image
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.worksheet.worksheet import Worksheet

REPO = Path(__file__).resolve().parents[3]
THEME_TABLE = REPO / "web" / "scripts" / "make_themes.py"
DEFAULT_THEME = "ff4"  # web/src/lib/preferences.ts: DEFAULT_STYLE
LOGO_PIXELS = 72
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


def band(cell: Cell, background: str, colour: str, *, size: int = 10) -> None:
    """A header band: a strong fill with light, bold capitals, as in the templates."""
    cell.fill = fill(background)
    cell.font = text(colour, size=size, bold=True)
    cell.alignment = Alignment(vertical="center", horizontal="left", indent=1)


def put_logo(sheet: Worksheet, theme: str) -> None:
    """The real sheet shows it with =IMAGE() from Yosan's web (design, section 2)."""
    svg = REPO / "web" / "public" / f"favicon-{theme}.svg"
    png = bytes(resvg_py.svg_to_bytes(svg_path=str(svg), width=256, height=256))
    logo = Image(BytesIO(png))
    logo.width = LOGO_PIXELS
    logo.height = LOGO_PIXELS
    sheet.add_image(logo, "A1")


def write_title(sheet: Worksheet, theme: str, title: str, updated: str) -> None:
    """Rows 1 to 3: the logo, a big title and the update time, on the theme's page colour."""
    palette = load_palette(theme)
    put_logo(sheet, theme)
    sheet.row_dimensions[1].height = 34
    sheet.row_dimensions[2].height = 22
    sheet["B1"] = title
    sheet["B1"].font = text(palette.ink, size=24, bold=True)
    sheet["B1"].alignment = Alignment(vertical="bottom")
    sheet["B2"] = updated
    sheet["B2"].font = text(palette.muted, size=10, italic=True)
    sheet.sheet_properties.tabColor = palette.brand
    sheet.sheet_view.showGridLines = False
