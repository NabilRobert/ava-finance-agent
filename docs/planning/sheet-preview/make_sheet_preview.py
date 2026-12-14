"""Writes the A6 sheet preview: the two tabs Yosan will build, filled with made-up holdings.

It stands in for design boards (D58): the build is checked against this file, and section 2
of `docs/planning/assets-google-sheet-design.md` says what each column holds. Everything in it
is synthetic. Open the .xlsx in Google Sheets (File, Import) to see it as a person would.

Run it from the repo root with:
    uv run --no-project --with openpyxl python docs/planning/sheet-preview/make_sheet_preview.py

What an .xlsx can't show: Google's "warning only" protection on the columns Yosan works out
(the preview notes it in the header's comment instead).
"""

from datetime import date
from pathlib import Path
from typing import NamedTuple

from openpyxl import Workbook
from openpyxl.comments import Comment
from openpyxl.styles import Font, PatternFill
from openpyxl.worksheet.datavalidation import DataValidation
from openpyxl.worksheet.worksheet import Worksheet

OUTPUT = Path(__file__).with_name("yosan-sheet-preview.xlsx")
HOLDINGS_TAB = "Aset & Hutang"
SUMMARY_TAB = "Ringkasan"
OWNED = "Dimiliki"
OWED = "Utang"
RUPIAH = '"Rp"#,##0'
PERCENT = "0.0%"
DAY = "d mmm yyyy"
HEADER_FILL = PatternFill("solid", fgColor="DDE6F0")
PENDING_FILL = PatternFill("solid", fgColor="FFF2A8")
PRICE_DAY = date(2026, 12, 14)
# The cash-like kinds counted as liquid (section 2); custom kinds are left out.
LIQUID_KINDS = ("Uang tunai", "Tabungan", "Dompet digital", "Mata uang asing")

# (header, is editable by the person in A6b); ✏️ marks the editable ones.
COLUMNS = (
    ("Jenis", True), ("Nama", True), ("Keterangan", True), ("Dimiliki/Utang", False),
    ("Jumlah", True), ("Satuan", False), ("Nilai (Rp)", False), ("Harga", False),
    ("Tanggal harga", False), ("Laju/tahun (%)", True), ("Harga beli", True),
    ("Tanggal beli", True), ("Ditambahkan", False), ("Ditutup", True),
    ("Catatan Yosan", False), ("kunci", False),
)  # fmt: skip
AMOUNT_FORMATS = {"IDR": "#,##0", "USD": '"USD "#,##0.00', "gram": '#,##0.### "g"'}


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
    Row("Properti", "Tanah Bogor", "200 m², warisan", OWNED, 420_000_000, "IDR", 420_000_000,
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
        None, None, None, None, AMOUNT_FORMATS[row.unit], None, RUPIAH, "#,##0", DAY,
        "0%", RUPIAH, DAY, DAY, DAY, None, None,
    ]  # fmt: skip


def _write_header(sheet: Worksheet) -> None:
    for column, (title, is_editable) in enumerate(COLUMNS, start=1):
        cell = sheet.cell(row=1, column=column, value=f"✏️ {title}" if is_editable else title)
        cell.font = Font(bold=True)
        cell.fill = HEADER_FILL
        if not is_editable:
            cell.comment = Comment(
                "Dihitung Yosan; di Google dilindungi (peringatan saja).", "Yosan"
            )
    sheet.freeze_panes = "A2"


def _show_pending_edit(sheet: Worksheet) -> None:
    """A6b: a rate typed in the sheet, waiting for ✅ on Telegram, kept as typed and yellow."""
    land_row = 2 + next(index for index, row in enumerate(ROWS) if row.name == "Tanah Bogor")
    cell = sheet.cell(row=land_row, column=10, value=0.10)
    cell.fill = PENDING_FILL
    cell.comment = Comment("menunggu ✅ di Telegram (8% → 10%)", "Yosan")


def write_holdings(sheet: Worksheet) -> None:
    _write_header(sheet)
    for index, row in enumerate(ROWS, start=2):
        for column, (value, number_format) in enumerate(
            zip(_cells(row, f"h{index - 1}"), _formats(row), strict=True), start=1
        ):
            cell = sheet.cell(row=index, column=column, value=value)
            if number_format and value is not None:
                cell.number_format = number_format
    _show_pending_edit(sheet)
    kinds = DataValidation(type="list", formula1='"' + ",".join(_kinds_in_use()) + '"')
    sheet.add_data_validation(kinds)
    kinds.add(f"A2:A{len(ROWS) + 1}")
    sheet.auto_filter.ref = f"A1:P{len(ROWS) + 1}"
    sheet.column_dimensions["P"].hidden = True
    for letter, width in zip("ABCDEFGHIJKLMNO", (16, 20, 26, 14, 14, 8, 16, 10, 13, 13, 15, 13,
                                                 13, 13, 22), strict=True):  # fmt: skip
        sheet.column_dimensions[letter].width = width


def _kinds_in_use() -> list[str]:
    seen: list[str] = []
    for row in ROWS:
        if row.kind not in seen:
            seen.append(row.kind)
    return seen


def _sum_of(side: str) -> str:
    return f"=SUMIF('{HOLDINGS_TAB}'!D:D,\"{side}\",'{HOLDINGS_TAB}'!G:G)"


def _kind_total(kind_cell: str, side_cell: str) -> str:
    tab = f"'{HOLDINGS_TAB}'"
    return f"=SUMIFS({tab}!G:G,{tab}!A:A,{kind_cell},{tab}!D:D,{side_cell})"


def _write_totals(sheet: Worksheet) -> None:
    sheet["A1"] = "Ringkasan Kekayaan Bersih"
    sheet["A1"].font = Font(bold=True, size=14)
    sheet["A2"] = "Diperbarui oleh Yosan: 14 Des 2026 10:32 WIB"
    sheet["A3"] = (
        "Ubah aset lewat Telegram atau web. Perubahan di sheet perlu ✅ dulu. "
        "Buat tab sendiri untuk catatan Anda."
    )
    for row, (label, formula) in enumerate(
        ((OWNED, _sum_of(OWNED)), (OWED, _sum_of(OWED)), ("Kekayaan bersih", "=B5-B6")), start=5
    ):
        sheet.cell(row=row, column=1, value=label).font = Font(bold=True)
        sheet.cell(row=row, column=2, value=formula).number_format = RUPIAH


def _sides_in_use() -> list[tuple[str, str]]:
    pairs: list[tuple[str, str]] = []
    for row in ROWS:
        if row.value is not None and (row.kind, row.side) not in pairs:
            pairs.append((row.kind, row.side))
    return pairs


def _write_by_kind(sheet: Worksheet, first_row: int) -> int:
    for column, title in enumerate(("Jenis", "Dimiliki/Utang", "Nilai (Rp)", "Porsi (%)"), 1):
        cell = sheet.cell(row=first_row, column=column, value=title)
        cell.font = Font(bold=True)
        cell.fill = HEADER_FILL
    row = first_row
    for row, (kind, side) in enumerate(_sides_in_use(), start=first_row + 1):
        side_total = "$B$5" if side == OWNED else "$B$6"
        sheet.cell(row=row, column=1, value=kind)
        sheet.cell(row=row, column=2, value=side)
        sheet.cell(
            row=row, column=3, value=_kind_total(f"A{row}", f"B{row}")
        ).number_format = RUPIAH
        sheet.cell(
            row=row, column=4, value=f"=IFERROR(C{row}/{side_total},0)"
        ).number_format = PERCENT
    return row


def _liquid_share() -> str:
    tab = f"'{HOLDINGS_TAB}'"
    parts = [f'SUMIFS({tab}!G:G,{tab}!A:A,"{kind}",{tab}!D:D,"{OWNED}")' for kind in LIQUID_KINDS]
    return f"=IFERROR(({'+'.join(parts)})/B5,0)"


def _write_indicators_and_footer(sheet: Worksheet, first_row: int) -> None:
    sheet.cell(row=first_row, column=1, value="Indikator").font = Font(bold=True)
    ratio = sheet.cell(row=first_row + 1, column=2, value="=IFERROR(B6/B5,0)")
    sheet.cell(row=first_row + 1, column=1, value="Rasio utang terhadap aset")
    ratio.number_format = PERCENT
    sheet.cell(
        row=first_row + 2, column=1, value="Porsi aset likuid (" + ", ".join(LIQUID_KINDS) + ")"
    )
    sheet.cell(row=first_row + 2, column=2, value=_liquid_share()).number_format = PERCENT
    credit = sheet.cell(row=first_row + 4, column=1, value="Harga emas & perak: goldprice.dev")
    credit.hyperlink = "https://goldprice.dev"
    sheet.cell(row=first_row + 5, column=1, value="Kurs: Frankfurter")


def write_summary(sheet: Worksheet) -> None:
    _write_totals(sheet)
    last_kind_row = _write_by_kind(sheet, first_row=9)
    _write_indicators_and_footer(sheet, first_row=last_kind_row + 2)
    sheet.column_dimensions["A"].width = 58
    sheet.column_dimensions["B"].width = 18
    sheet.column_dimensions["C"].width = 18


def main() -> None:
    workbook = Workbook()
    summary = workbook.active
    assert summary is not None
    summary.title = SUMMARY_TAB
    write_summary(summary)
    write_holdings(workbook.create_sheet(HOLDINGS_TAB))
    workbook.save(OUTPUT)
    print(f"wrote {OUTPUT}")


if __name__ == "__main__":
    main()
