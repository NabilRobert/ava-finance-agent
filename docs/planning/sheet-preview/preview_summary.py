"""The preview's Ringkasan tab: owned and owed side by side, net worth in a box, indicators.

The layout mixes three templates chosen for it: the financial statement's two blocks with
dark bands, sub-bands and tinted value columns; the budget's big title; and the vision
sheet's coloured step headings. No charts yet. Every figure is a formula over the
Aset & Hutang tab, and every colour comes from the person's theme.
"""

from collections.abc import Sequence
from dataclasses import dataclass

from openpyxl.worksheet.worksheet import Worksheet
from preview_style import Palette, align, band, fill, grid, load_palette, text, write_title

HOLDINGS_TAB = "'Aset & Hutang'"
RUPIAH = '"Rp"#,##0'
PERCENT = "0.0%"
FIRST_ROW = 5  # under the title rows
# The cash-like kinds counted as liquid (section 2); custom kinds are left out.
LIQUID_KINDS = ("Uang tunai", "Tabungan", "Dompet digital", "Mata uang asing")

# A group of kinds under one sub-band, like the statement's "current" and "fixed" assets.
type Group = tuple[str, Sequence[str]]


@dataclass(frozen=True)
class Block:
    """One side of the statement: where it starts, its heading, its band colours."""

    left: int
    title: str
    background: str
    colour: str
    side: str


def _letter(column: int) -> str:
    return chr(ord("A") + column - 1)


def _kind_total(kind_cell: str, side: str) -> str:
    tab = HOLDINGS_TAB
    return f'=SUMIFS({tab}!G:G,{tab}!A:A,{kind_cell},{tab}!D:D,"{side}")'


def _write_sub_band(sheet: Worksheet, row: int, left: int, label: str, palette: Palette) -> None:
    band(sheet.cell(row=row, column=left, value=label), palette.on_brand_muted, palette.ink, size=9)
    for offset in (1, 2):
        sheet.cell(row=row, column=left + offset).fill = fill(palette.on_brand_muted)


def _write_kind_row(sheet: Worksheet, row: int, block: Block, kind: str, palette: Palette) -> None:
    name = sheet.cell(row=row, column=block.left, value=kind)
    name.font = text(palette.ink)
    align(name, wrap=True)
    value = sheet.cell(row=row, column=block.left + 1)
    value.value = _kind_total(name.coordinate, block.side)
    share = sheet.cell(row=row, column=block.left + 2)
    for cell, number_format in ((value, RUPIAH), (share, PERCENT)):
        cell.number_format = number_format
        cell.fill = fill(palette.card if row % 2 else palette.sunk)
        cell.font = text(palette.ink)
        align(cell, is_number=True)
    for cell in (name, value, share):
        cell.border = grid(palette)


def _write_total_row(sheet: Worksheet, row: int, block: Block, kind_rows: Sequence[int]) -> None:
    """The total band, then each kind's share of it."""
    value_letter = _letter(block.left + 1)
    label = sheet.cell(row=row, column=block.left, value=f"TOTAL {block.title}")
    band(label, block.background, block.colour)
    total = sheet.cell(row=row, column=block.left + 1)
    total.value = f"=SUM({value_letter}{FIRST_ROW + 1}:{value_letter}{row - 1})"
    band(total, block.background, block.colour)
    align(total, is_number=True)
    total.number_format = RUPIAH
    band(sheet.cell(row=row, column=block.left + 2), block.background, block.colour)
    for kind_row in kind_rows:
        share = sheet.cell(row=kind_row, column=block.left + 2)
        share.value = f"=IFERROR({value_letter}{kind_row}/${value_letter}${row},0)"


def _write_block(sheet: Worksheet, block: Block, groups: Sequence[Group], palette: Palette) -> int:
    """A band, then each group's sub-band and kinds, then a total row. Returns the total's
    row."""
    for offset, label in enumerate((block.title, "NILAI (Rp)", "PORSI")):
        heading = sheet.cell(row=FIRST_ROW, column=block.left + offset, value=label)
        band(heading, block.background, block.colour, is_centred=True)
    row = FIRST_ROW + 1
    kind_rows: list[int] = []
    for label, kinds in groups:
        if label:
            _write_sub_band(sheet, row, block.left, label, palette)
            row += 1
        for kind in kinds:
            _write_kind_row(sheet, row, block, kind, palette)
            kind_rows.append(row)
            row += 1
    _write_total_row(sheet, row, block, kind_rows)
    return row


def _write_net_worth(sheet: Worksheet, row: int, totals: tuple[str, str], palette: Palette) -> None:
    """The statement's "net assets" box: the one figure people look for, large."""
    owned, owed = totals
    label = sheet.cell(row=row, column=6, value="KEKAYAAN BERSIH")
    band(label, palette.ledge, palette.on_brand, size=12)
    figure = sheet.cell(row=row, column=7, value=f"={owned}-{owed}")
    band(figure, palette.ledge, palette.on_brand, size=14)
    align(figure, is_number=True)
    figure.number_format = RUPIAH
    note = sheet.cell(row=row, column=8, value="Dimiliki dikurangi utang")
    band(note, palette.ledge, palette.on_brand_muted, size=8)


def _liquid_share(owned: str) -> str:
    tab = HOLDINGS_TAB
    parts = [f'SUMIFS({tab}!G:G,{tab}!A:A,"{kind}",{tab}!D:D,"Dimiliki")' for kind in LIQUID_KINDS]
    return f"=IFERROR(({'+'.join(parts)})/{owned},0)"


def _write_indicators(
    sheet: Worksheet, row: int, totals: tuple[str, str], palette: Palette
) -> None:
    """The vision sheet's coloured step heading, then the template's two health figures."""
    owned, owed = totals
    heading = sheet.cell(row=row, column=2, value="Indikator")
    heading.font = text(palette.accent, size=13, bold=True)
    lines = (
        ("Rasio utang terhadap aset", f"=IFERROR({owed}/{owned},0)"),
        ("Porsi aset likuid", _liquid_share(owned)),
    )
    for offset, (label, formula) in enumerate(lines, start=1):
        name = sheet.cell(row=row + offset, column=2, value=label)
        name.font = text(palette.ink)
        align(name)
        figure = sheet.cell(row=row + offset, column=3, value=formula)
        figure.number_format = PERCENT
        align(figure, is_number=True)
        figure.font = text(palette.ink, bold=True)
        figure.fill = fill(palette.sunk)
    liquid = "Likuid: " + ", ".join(LIQUID_KINDS).lower() + ". Angka saja, bukan saran."
    sheet.cell(row=row + 3, column=2, value=liquid).font = text(palette.muted, size=8, italic=True)


def _write_footer(sheet: Worksheet, row: int, palette: Palette) -> None:
    credit = sheet.cell(row=row, column=2, value="Harga emas & perak: goldprice.dev")
    credit.hyperlink = "https://goldprice.dev"
    credit.font = text(palette.brand, size=8)
    sheet.cell(row=row + 1, column=2, value="Kurs: Frankfurter").font = text(palette.muted, size=8)


def write_summary(
    sheet: Worksheet, theme: str, owned_kinds: Sequence[str], owed_kinds: Sequence[str]
) -> None:
    palette = load_palette(theme)
    updated = "Diperbarui oleh Yosan: 14 Des 2026 10:32 WIB"
    write_title(sheet, theme, "Ringkasan Kekayaan Bersih", updated)
    sheet["B3"] = "Ubah aset lewat Telegram atau web. Perubahan di sheet perlu ✅ dulu."
    sheet["B3"].font = text(palette.muted, size=9)
    liquid = [kind for kind in owned_kinds if kind in LIQUID_KINDS]
    other = [kind for kind in owned_kinds if kind not in LIQUID_KINDS]
    owned_block = Block(2, "ASET", palette.brand, palette.on_brand, "Dimiliki")
    owed_block = Block(6, "UTANG", palette.accent, palette.on_accent, "Utang")
    owned_groups: list[Group] = [("LIKUID", liquid), ("NON-LIKUID", other)]
    owned_total = _write_block(sheet, owned_block, owned_groups, palette)
    owed_total = _write_block(sheet, owed_block, [("", owed_kinds)], palette)
    totals = (f"C{owned_total}", f"G{owed_total}")
    _write_net_worth(sheet, owed_total + 2, totals, palette)
    _write_indicators(sheet, owned_total + 2, totals, palette)
    _write_footer(sheet, owned_total + 7, palette)
    for letter, width in zip("ABCDEFGH", (14, 30, 17, 9, 3, 24, 19, 22), strict=True):
        sheet.column_dimensions[letter].width = width
    for page_row in sheet.iter_rows(min_row=1, max_row=3, max_col=8):
        for cell in page_row:
            cell.fill = fill(palette.page)
