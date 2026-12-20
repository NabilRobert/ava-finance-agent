"""The Sheets API's building blocks: typed cell values, text looks, number patterns, and the
requests that write them.

Every value is written with its type (design, section 2), so Google never parses what Yosan
writes: a name like `=IMPORTXML(...)` stays text. Looks go per range (`repeatCell`), never
per cell, which keeps a 100-holding update far below the size a per-cell write reached in
the API test (section 5). Field masks are plain dotted paths: Google rejects a whole batch
over one bad mask.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date, time
from decimal import Decimal

from ava.holdings.asset_units import CURRENCY_DIGITS, CURRENCY_SYMBOLS
from ava.sheet.google_json import JsonObject, JsonValue, Request
from ava.sheet.render.palette import colour

SERIAL_DAY_ZERO = date(1899, 12, 30)  # a Sheets date serial counts days from here
SECONDS_PER_DAY = 24 * 60 * 60  # a Sheets time is a fraction of a day
FONT = "Arial"
BODY_POINTS = 10
PIXELS_PER_POINT = 96 / 72
# A value or text format whose parts are replaced whole rather than field by field.
WHOLE_PARTS = frozenset({"backgroundColorStyle", "foregroundColorStyle", "numberFormat", "link"})


@dataclass(frozen=True)
class Formula:
    text: str


type Value = str | int | Decimal | date | time | Formula | None


@dataclass(frozen=True)
class Cell:
    value: Value
    pattern: str | None = None  # a number pattern that differs from row to row


def typed(value: Value) -> JsonObject:
    """A Sheets ExtendedValue: text as text, numbers as numbers, dates as serials, a time of
    day as its fraction of the day."""
    if isinstance(value, Formula):
        return {"formulaValue": value.text}
    if isinstance(value, str):
        return {"stringValue": value}
    if isinstance(value, date):
        return {"numberValue": (value - SERIAL_DAY_ZERO).days}
    if isinstance(value, time):
        seconds = value.hour * 3600 + value.minute * 60 + value.second
        return {"numberValue": seconds / SECONDS_PER_DAY}
    if isinstance(value, Decimal):
        return {"numberValue": float(value)}
    return {"numberValue": value}


def cell_data(cell: Cell) -> JsonObject:
    data: JsonObject = {}
    if cell.value is not None:
        data["userEnteredValue"] = typed(cell.value)
    if cell.pattern is not None:
        data["userEnteredFormat"] = {"numberFormat": {"type": "NUMBER", "pattern": cell.pattern}}
    return data


def decimal_places(number: Decimal) -> int:
    exponent = number.normalize().as_tuple().exponent
    return -exponent if isinstance(exponent, int) and exponent < 0 else 0


def digits_pattern(places: int) -> str:
    """Exactly `places` decimals: Google shows "10." under an optional "#.###"."""
    return "#,##0" + ("." + "0" * places if places else "")


def currency_pattern(currency: str) -> str:
    """The currency's own decimals: none for rupiah and yen, two for dollars."""
    return digits_pattern(CURRENCY_DIGITS[currency])


def money_pattern(currency: str) -> str:
    """Rp1.250.000 or ¥1,250 for a home currency, USD 1,050.00 for any other."""
    symbol = CURRENCY_SYMBOLS.get(currency)
    prefix = f'"{symbol}"' if symbol else f'"{currency} "'
    return prefix + currency_pattern(currency)


def number_format(pattern: str, *, is_date: bool = False) -> JsonObject:
    return {"numberFormat": {"type": "DATE" if is_date else "NUMBER", "pattern": pattern}}


def text_look(
    hex_colour: str,
    *,
    points: int = BODY_POINTS,
    bold: bool = False,
    italic: bool = False,
    link: str | None = None,
) -> JsonObject:
    """A text format; with `link`, the text links there, the link last in the field mask."""
    text_format: JsonObject = {
        "fontFamily": FONT,
        "fontSize": points,
        "bold": bold,
        "italic": italic,
        "foregroundColorStyle": colour(hex_colour),
    }
    if link is not None:
        text_format["link"] = {"uri": link}
    return {"textFormat": text_format}


def background(hex_colour: str) -> JsonObject:
    return {"backgroundColorStyle": colour(hex_colour)}


def placed(*, centred: bool = False, wrap: bool = False) -> JsonObject:
    """Every cell centred top to bottom; column titles in the middle, the rest on the left."""
    look: JsonObject = {
        "verticalAlignment": "MIDDLE",
        "horizontalAlignment": "CENTER" if centred else "LEFT",
    }
    if wrap:
        look["wrapStrategy"] = "WRAP"
    return look


def area(tab_id: int, rows: tuple[int, int], columns: tuple[int, int]) -> dict[str, int]:
    """A GridRange: 0-based, the end left out."""
    return {
        "sheetId": tab_id,
        "startRowIndex": rows[0],
        "endRowIndex": rows[1],
        "startColumnIndex": columns[0],
        "endColumnIndex": columns[1],
    }


def mask(look: Mapping[str, JsonValue], prefix: str = "userEnteredFormat") -> str:
    """The plain dotted paths of exactly the parts given, so nothing else is touched."""
    paths: list[str] = []
    for key, part in look.items():
        path = f"{prefix}.{key}"
        if isinstance(part, dict) and key not in WHOLE_PARTS:
            paths.append(mask(part, path))
        else:
            paths.append(path)
    return ",".join(paths)


def repeat(grid: Mapping[str, int], look: Mapping[str, JsonValue]) -> Request:
    return {
        "repeatCell": {"range": grid, "cell": {"userEnteredFormat": look}, "fields": mask(look)}
    }


def write(tab_id: int, top: int, left: int, rows: Sequence[Sequence[Cell]]) -> Request:
    """Values from a corner, with the number patterns that differ per row; the rest of each
    cell's look comes per range. With a pattern, the mask replaces every written cell's
    number format, so a range's format must come after this."""
    has_patterns = any(cell.pattern is not None for row in rows for cell in row)
    fields = (
        "userEnteredValue,userEnteredFormat.numberFormat" if has_patterns else "userEnteredValue"
    )
    return {
        "updateCells": {
            "start": {"sheetId": tab_id, "rowIndex": top, "columnIndex": left},
            "rows": [{"values": [cell_data(cell) for cell in row]} for row in rows],
            "fields": fields,
        }
    }


def text_colours(tab_id: int, top: int, column: int, colours: Sequence[str]) -> Request:
    """One column's text colours, cell by cell from `top`, and nothing else of the cells:
    for a colour that follows each row's value, which no per-range look can."""
    rows = [
        {"values": [{"userEnteredFormat": {"textFormat": {"foregroundColorStyle": colour(hex)}}}]}
        for hex in colours
    ]
    return {
        "updateCells": {
            "start": {"sheetId": tab_id, "rowIndex": top, "columnIndex": column},
            "rows": rows,
            "fields": "userEnteredFormat.textFormat.foregroundColorStyle",
        }
    }


def clear(tab_id: int) -> Request:
    """Every cell's value, look, dropdown and note, so no row of an earlier, longer write
    or of the template is left. Pictures sit over the cells, so the logo stays."""
    return {
        "updateCells": {
            "range": {"sheetId": tab_id},
            "fields": "userEnteredValue,userEnteredFormat,dataValidation,note",
        }
    }


def borders(grid: Mapping[str, int], hex_colour: str) -> Request:
    thin: JsonObject = {"style": "SOLID", "colorStyle": colour(hex_colour)}
    sides = ("top", "bottom", "left", "right", "innerHorizontal", "innerVertical")
    return {"updateBorders": {"range": grid, **dict.fromkeys(sides, thin)}}


def size(tab_id: int, dimension: str, start: int, pixels: int, *, hidden: bool = False) -> Request:
    properties: JsonObject = {"pixelSize": pixels}
    fields = "pixelSize"
    if hidden:
        properties["hiddenByUser"] = True
        fields += ",hiddenByUser"
    span = {"sheetId": tab_id, "dimension": dimension, "startIndex": start, "endIndex": start + 1}
    return {
        "updateDimensionProperties": {"range": span, "properties": properties, "fields": fields}
    }


def row_height(tab_id: int, row: int, points: int) -> Request:
    return size(tab_id, "ROWS", row, round(points * PIXELS_PER_POINT))
