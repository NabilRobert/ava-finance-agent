"""Writes the A6 sheet preview: the two tabs Yosan will build, filled with made-up holdings.

It stands in for design boards (D58): the build is checked against this file, and section 2
of `docs/planning/assets-google-sheet-design.md` says what each column holds. Everything in it
is synthetic. Open the .xlsx in Google Sheets (File, Import) to see it as a person would.
The look is in `preview_style.py`, the Ringkasan tab in `preview_summary.py`.

Run it from the repo root with:
    uv run --no-project --with openpyxl --with resvg-py \\
        python docs/planning/sheet-preview/make_sheet_preview.py [mot|dun|ddo|ff4] [--template]

The theme is the person's (design, section 2); FF4, the default, writes
`yosan-sheet-preview.xlsx`, the one kept in the repo, and the others add their name.

What an .xlsx can't show: Google's "warning only" protection on the columns Yosan works out
(the header's comment says so instead).

`--template` writes the theme's template instead, `yosan-sheet-template-<theme>.xlsx`: the
same two tabs, then Catatan and Per bulan (sheet 2.1), each with the logo and no values
(`write_blank_tab`), in the order src/ava/sheet/templates.py copies them by. Yosan
copies a template's tabs into a person's sheet, logo included (design, section 5), so a
template holds no made-up rows: they would show if a write failed. Import it into Google
Sheets as a native Google Sheet (File, Import, or upload and File, Save as Google Sheets),
never as an .xlsx opened in Sheets.
"""

import sys
from datetime import date
from pathlib import Path
from typing import NamedTuple

from openpyxl import Workbook
from openpyxl.comments import Comment
from openpyxl.worksheet.datavalidation import DataValidation
from openpyxl.worksheet.worksheet import Worksheet
from preview_style import (
    DEFAULT_THEME,
    PENDING,
    Palette,
    align,
    band,
    fill,
    fit_column,
    grid,
    load_palette,
    text,
    write_blank_tab,
    write_title,
)
from preview_summary import write_summary

FOLDER = Path(__file__).parent
OWNED = "Dimiliki"
OWED = "Utang"
HEADER_ROW = 4  # rows 1 to 3 are the logo, the title and the update time
HEADER_ROW_POINTS = 24  # one line of titles: the columns are sized to fit them
RUPIAH = '"Rp"#,##0'
DAY = "d mmm yyyy"
PRICE_DAY = date(2026, 12, 14)
VALUE_COLUMN = 7  # Nilai, tinted like the statement's value columns
RATE_COLUMN = 10
# Free text wraps so nothing is cut off: Jenis, Nama, Keterangan, Catatan Yosan.
TEXT_COLUMNS = (1, 2, 3, 15)

# (header, is editable by the person in A6b); a ✏️ after the name marks the editable ones,
# so every header starts at the same place.
COLUMNS = (
    ("Jenis", True), ("Nama", True), ("Keterangan", True), ("Dimiliki/Utang", False),
    ("Jumlah", True), ("Satuan", False), ("Nilai (Rp)", False), ("Harga", False),
    ("Tanggal harga", False), ("Laju/tahun (%)", True), ("Harga beli", True),
    ("Tanggal beli", True), ("Ditambahkan", False), ("Ditutup", True),
    ("Catatan Yosan", False), ("kunci", False),
)  # fmt: skip
AMOUNT_FORMATS = {"IDR": "#,##0", "USD": '"USD "#,##0.00', "gram": '#,##0.###" g"'}
# Google Sheets shows "10. g" for a whole number under "#,##0.###", so whole grams get this.
WHOLE_GRAMS = '#,##0" g"'


def _amount_format(row: "Row") -> str:
    if row.unit == "gram" and float(row.amount).is_integer():
        return WHOLE_GRAMS
    return AMOUNT_FORMATS[row.unit]


class Row(NamedTuple):
    kind: str
    name: str
    description: str
    side: str
    amount: float
    unit: str
    value: int | None  # None: closed, or no price yet
    price: float | None = None  # blank for gold and silver (goldprice.dev's terms)
    rate: float | None = None
    bought_for: int | None = None
    bought_on: date | None = None
    added_on: date = date(2026, 12, 13)
    closed_on: date | None = None
    note: str = ""


ROWS = (
    Row("Uang tunai", "Dompet rumah", "", OWNED, 2_500_000, "IDR", 2_500_000),
    Row("Tabungan", "Tabungan utama", "dana darurat", OWNED, 45_000_000, "IDR", 45_000_000),
    Row("Tabungan", "Deposito lama", "", OWNED, 20_000_000, "IDR", None,
        closed_on=date(2026, 12, 13)),
    Row("Dompet digital", "Dompet digital", "", OWNED, 750_000, "IDR", 750_000),
    Row("Mata uang asing", "Dolar tunai", "sisa liburan", OWNED, 1_000, "USD", 16_250_000,
        price=16_250),
    Row("Emas", "Emas batangan", "10 g, di brankas", OWNED, 10, "gram", 16_500_000),
    Row("Properti", "Tanah Bogor", "200 m², warisan dari orang tua, dekat jalan raya", OWNED,
        420_000_000, "IDR", 420_000_000,
        rate=0.08, bought_for=300_000_000, bought_on=date(2020, 3, 1),
        note="perkiraan (+8%/thn)"),
    Row("Kendaraan", "Motor", "dipakai harian", OWNED, 18_000_000, "IDR", 18_000_000,
        rate=-0.15, note="perkiraan (-15%/thn)"),
    Row("Saham", "Saham contoh", "jenis buatan sendiri (D61)", OWNED, 10_000_000, "IDR",
        10_000_000),
    Row("Piutang", "Pinjaman ke saudara", "", OWNED, 3_000_000, "IDR", 3_000_000),
    Row("Utang", "KPR rumah", "sisa pokok", OWED, 250_000_000, "IDR", 250_000_000),
    Row("Utang", "Kartu kredit", "", OWED, 4_200_000, "IDR", 4_200_000),
    Row("Lainnya", "Arisan", "", OWED, 1_000_000, "IDR", 1_000_000),
)  # fmt: skip


def _cells(row: Row, key: str) -> list[object]:
    return [
        row.kind, row.name, row.description, row.side, row.amount, row.unit, row.value,
        row.price, PRICE_DAY if row.unit != "IDR" else None, row.rate, row.bought_for,
        row.bought_on, row.added_on, row.closed_on, row.note, key,
    ]  # fmt: skip


def _formats(row: Row) -> list[str | None]:
    return [
        None, None, None, None, _amount_format(row), None, RUPIAH, "#,##0", DAY,
        "0%", RUPIAH, DAY, DAY, DAY, None, None,
    ]  # fmt: skip


def _write_header(sheet: Worksheet, palette: Palette) -> None:
    sheet.row_dimensions[HEADER_ROW].height = HEADER_ROW_POINTS
    for column, (title, is_editable) in enumerate(COLUMNS, start=1):
        label = f"{title.upper()} ✏️" if is_editable else title.upper()
        cell = sheet.cell(row=HEADER_ROW, column=column, value=label)
        background = palette.ledge if is_editable else palette.brand
        band(cell, background, palette.on_brand, size=9, is_centred=True)
        if not is_editable:
            note = "Dihitung Yosan; di Google dilindungi (peringatan saja)."
            cell.comment = Comment(note, "Yosan")
    sheet.freeze_panes = sheet.cell(row=HEADER_ROW + 1, column=3)


def _style_row(sheet: Worksheet, sheet_row: int, row: Row, palette: Palette) -> None:
    """Banded rows; Nilai tinted; owed in the accent; a closed holding greyed out."""
    background = palette.card if sheet_row % 2 else palette.sunk
    colour = palette.muted if row.closed_on else palette.ink
    for column in range(1, len(COLUMNS) + 1):
        cell = sheet.cell(row=sheet_row, column=column)
        cell.fill = fill(palette.on_brand_muted if column == VALUE_COLUMN else background)
        cell.font = text(colour, italic=row.closed_on is not None, bold=column == VALUE_COLUMN)
        cell.border = grid(palette)
    if row.side == OWED:
        sheet.cell(row=sheet_row, column=4).font = text(palette.accent, bold=True)


def _show_pending_edit(sheet: Worksheet) -> None:
    """A6b: a rate typed in the sheet, waiting for ✅ on Telegram, kept as typed and yellow."""
    index = next(index for index, row in enumerate(ROWS) if row.name == "Tanah Bogor")
    cell = sheet.cell(row=HEADER_ROW + 1 + index, column=RATE_COLUMN, value=0.10)
    cell.fill = fill(PENDING)
    cell.comment = Comment("menunggu ✅ di Telegram (8% → 10%)", "Yosan")


def _add_kind_dropdown(sheet: Worksheet, last_row: int) -> None:
    kinds = list(dict.fromkeys(row.kind for row in ROWS))
    dropdown = DataValidation(type="list", formula1='"' + ",".join(kinds) + '"')
    sheet.add_data_validation(dropdown)
    dropdown.add(f"A{HEADER_ROW + 1}:A{last_row}")


def _fill_rows(sheet: Worksheet, palette: Palette) -> None:
    for sheet_row, row in enumerate(ROWS, start=HEADER_ROW + 1):
        _style_row(sheet, sheet_row, row, palette)
        values = zip(_cells(row, f"h{sheet_row - HEADER_ROW}"), _formats(row), strict=True)
        for column, (value, number_format) in enumerate(values, start=1):
            cell = sheet.cell(row=sheet_row, column=column, value=value)
            if number_format and value is not None:
                cell.number_format = number_format
            align(cell, wrap=column in TEXT_COLUMNS)


def write_holdings(sheet: Worksheet, theme: str) -> None:
    palette = load_palette(theme)
    write_title(sheet, theme, "Aset & Hutang", "Diperbarui oleh Yosan: 14 Des 2026 10:32 WIB")
    _write_header(sheet, palette)
    _fill_rows(sheet, palette)
    last_row = HEADER_ROW + len(ROWS)
    _show_pending_edit(sheet)
    _add_kind_dropdown(sheet, last_row)
    sheet.auto_filter.ref = f"A{HEADER_ROW}:P{last_row}"
    for column in range(1, len(COLUMNS) + 1):
        header = sheet.cell(row=HEADER_ROW, column=column)
        entries = [
            sheet.cell(row=row, column=column) for row in range(HEADER_ROW + 1, last_row + 1)
        ]
        fit_column(sheet, column, header, entries)
    sheet.column_dimensions["P"].hidden = True
    for page_row in sheet.iter_rows(min_row=1, max_row=3, max_col=len(COLUMNS)):
        for cell in page_row:
            cell.fill = fill(palette.page)


def _kinds_with_value(side: str) -> list[str]:
    rows = (row for row in ROWS if row.side == side and row.value is not None)
    return list(dict.fromkeys(row.kind for row in rows))


# After Ringkasan, in the order src/ava/sheet/templates.py copies them by (index 1 to 3).
TEMPLATE_TAIL = ("Aset & Hutang", "Catatan", "Per bulan")


def write_template(theme: str) -> Path:
    workbook = Workbook()
    summary = workbook.active
    assert summary is not None
    summary.title = "Ringkasan"
    write_blank_tab(summary, theme)
    for title in TEMPLATE_TAIL:
        write_blank_tab(workbook.create_sheet(title), theme)
    output = FOLDER / f"yosan-sheet-template-{theme}.xlsx"
    workbook.save(output)
    return output


def main() -> None:
    arguments = [argument for argument in sys.argv[1:] if argument != "--template"]
    theme = arguments[0] if arguments else DEFAULT_THEME
    if "--template" in sys.argv:
        print(f"wrote {write_template(theme)}")
        return
    workbook = Workbook()
    summary = workbook.active
    assert summary is not None
    summary.title = "Ringkasan"
    write_summary(summary, theme, _kinds_with_value(OWNED), _kinds_with_value(OWED))
    write_holdings(workbook.create_sheet("Aset & Hutang"), theme)
    suffix = "" if theme == DEFAULT_THEME else f"-{theme}"
    output = FOLDER / f"yosan-sheet-preview{suffix}.xlsx"
    workbook.save(output)
    print(f"wrote {output}")


if __name__ == "__main__":
    main()
