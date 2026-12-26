"""Every word the Catatan and Per bulan tabs show (sheet 2.1, section 2), in the sheet's three
languages. Kept apart from words.py, whose words are the first two tabs'.

The types are the web's own words (web/src/i18n/*/app.ts: spending, income), so a filter in
the sheet reads as the web's Catatan page does.
"""

from dataclasses import dataclass
from typing import Final

from ava.content.chat_tables import ChatChannel
from ava.content.sheet_tables import SheetLanguage
from ava.metadata.vocabulary import EntryDirection


@dataclass(frozen=True)
class EntryWords:
    entries_tab: str
    monthly_tab: str
    entries_note: str  # {year}: the first year not in the tab
    monthly_note: str  # {tab}: the Catatan tab's name
    headers: tuple[str, ...]  # columns A to I, in capitals
    directions: dict[EntryDirection, str]
    sources: dict[ChatChannel, str]
    receipt_mark: str
    per_month: str  # {symbol}: the block's currency
    month_headers: tuple[str, str, str, str]  # month, spending, income, difference
    month_pattern: str  # a month's date cell
    stopped: str  # {day} {month} {year}: written once on switching the tabs off
    protection: str  # the warning-only protection's description

    def __post_init__(self) -> None:
        # Checked at import: an entry from a channel with no word stopped the whole tab's
        # update with a KeyError, every retry, once WhatsApp entries came in (bug 130).
        missing = set(ChatChannel) - set(self.sources)
        if missing:
            raise ValueError(f"EntryWords.sources has no word for {sorted(missing)}: add one")


ENTRY_WORDS: Final = {
    SheetLanguage.ID: EntryWords(
        entries_tab="Catatan",
        monthly_tab="Per bulan",
        entries_note=(
            "Ubah catatan lewat Telegram, WhatsApp atau web; perubahan di sini ditimpa. "
            "Catatan sebelum {year}: unduh dari Yosan (ekspor)."
        ),
        monthly_note="Dihitung dari tab {tab}, satu blok per mata uang.",
        headers=(
            "TANGGAL",
            "JAM",
            "NAMA",
            "KATEGORI",
            "JENIS",
            "JUMLAH",
            "MATA UANG",
            "STRUK",
            "SUMBER",
        ),
        directions={EntryDirection.SPENDING: "Pengeluaran", EntryDirection.INCOME: "Pemasukan"},
        sources={
            ChatChannel.TELEGRAM: "Telegram",
            ChatChannel.WEB: "Web",
            ChatChannel.WHATSAPP: "WhatsApp",
        },
        receipt_mark="✓",
        per_month="PER BULAN ({symbol})",
        month_headers=("BULAN", "PENGELUARAN", "PEMASUKAN", "SELISIH"),
        month_pattern="mmm yyyy",
        stopped="Yosan berhenti memperbarui catatan ini pada {day} {month} {year}",
        protection="Ditulis oleh Yosan: ubah lewat Telegram, WhatsApp atau web",
    ),
    SheetLanguage.EN: EntryWords(
        entries_tab="Entries",
        monthly_tab="By month",
        entries_note=(
            "Change entries on Telegram, WhatsApp or the web; changes here are overwritten. "
            "Entries before {year}: download them from Yosan (export)."
        ),
        monthly_note="Worked out from the {tab} tab, one block per currency.",
        headers=(
            "DATE",
            "TIME",
            "NAME",
            "CATEGORY",
            "TYPE",
            "AMOUNT",
            "CURRENCY",
            "RECEIPT",
            "SOURCE",
        ),
        directions={EntryDirection.SPENDING: "Spending", EntryDirection.INCOME: "Income"},
        sources={
            ChatChannel.TELEGRAM: "Telegram",
            ChatChannel.WEB: "Web",
            ChatChannel.WHATSAPP: "WhatsApp",
        },
        receipt_mark="✓",
        per_month="BY MONTH ({symbol})",
        month_headers=("MONTH", "SPENDING", "INCOME", "DIFFERENCE"),
        month_pattern="mmm yyyy",
        stopped="Yosan stopped updating these entries on {day} {month} {year}",
        protection="Written by Yosan: change entries on Telegram, WhatsApp or the web",
    ),
    SheetLanguage.JA: EntryWords(
        entries_tab="記録",
        monthly_tab="月別",
        entries_note=(
            "記録の変更はTelegram、WhatsApp、ウェブで。ここでの変更は上書きされます。"
            "{year}年より前の記録はYosanからダウンロード（エクスポート）できます。"
        ),
        monthly_note="「{tab}」タブから計算。通貨ごとに1つの表。",
        headers=("日付", "時刻", "名前", "カテゴリ", "種別", "金額", "通貨", "レシート", "記録元"),
        directions={EntryDirection.SPENDING: "支出", EntryDirection.INCOME: "収入"},
        sources={
            ChatChannel.TELEGRAM: "Telegram",
            ChatChannel.WEB: "ウェブ",
            ChatChannel.WHATSAPP: "WhatsApp",
        },
        receipt_mark="✓",
        per_month="月別 ({symbol})",
        month_headers=("月", "支出", "収入", "差額"),
        month_pattern="yyyy/m",
        stopped="Yosanは{year}年{month}月{day}日にこの記録の更新を停止しました",
        protection="Yosanが書き込み: 変更はTelegram、WhatsApp、ウェブで",
    ),
}
