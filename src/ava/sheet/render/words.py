"""Every word the Google Sheet shows, in the sheet's three languages (design, section 2).

The tab names, headers, labels, Yosan's notes and the footer all live here, so the logic
never types a word. Kind names are not here: they come from the bot's own list
(`FIXED_KIND_NAMES`), so the sheet says what `/aset` says. Each language also carries how
its spreadsheet locale reads a formula and a date.
"""

from dataclasses import dataclass
from typing import Final

from ava.content.sheet_tables import SheetLanguage


@dataclass(frozen=True)
class SheetWords:
    locale: str  # the spreadsheet's locale, set first in every update
    separator: str  # a formula's argument separator in that locale
    decimal_mark: str  # in a note's rate, written as text
    date_pattern: str  # a date cell's number format
    # A copy of src/bot/lines_*.py's months: ava can't import bot.
    months: tuple[str, ...]  # for the update time, written as text
    when: str  # the update time: {day} {month} {year} {time}
    list_separator: str
    summary_tab: str
    holdings_tab: str
    summary_title: str
    updated: str  # {when}
    stopped: str  # {day} {month} {year}: written once on disconnecting (design, section 4)
    how_to_change: str
    headers: tuple[str, ...]  # columns A to O, in capitals; {symbol} is the home currency's
    owned: str
    owed: str
    gram: str
    estimate: str  # {rate}
    stale: str  # {days}
    no_price: str
    assets: str
    debts: str
    value_heading: str  # {symbol}
    share_heading: str
    total: str  # {block}
    liquid: str
    non_liquid: str
    net_worth: str
    net_worth_note: str
    indicators: str
    debt_ratio: str
    liquid_share: str
    figures_only: str  # {kinds}
    figures_only_plain: str  # the same note when nothing held is liquid
    excluded: str  # {count}
    metals_credit: str
    rates_credit: str


METALS_SOURCE_URL: Final = "https://goldprice.dev"  # D53: credited with its link

WORDS: Final = {
    SheetLanguage.ID: SheetWords(
        locale="in_ID",
        separator=";",  # Indonesian's decimal mark is the comma
        decimal_mark=",",
        date_pattern="d mmm yyyy",
        months=("Jan", "Feb", "Mar", "Apr", "Mei", "Jun", "Jul", "Agu", "Sep", "Okt", "Nov", "Des"),
        when="{day} {month} {year} {time}",
        list_separator=", ",
        summary_tab="Ringkasan",
        holdings_tab="Aset & Hutang",
        summary_title="Ringkasan Kekayaan Bersih",
        updated="Diperbarui oleh Yosan: {when}",
        stopped="Yosan berhenti memperbarui sheet ini pada {day} {month} {year}",
        how_to_change="Ubah aset lewat Telegram, WhatsApp atau web.",
        headers=(
            "JENIS",
            "NAMA",
            "KETERANGAN",
            "DIMILIKI/UTANG",
            "JUMLAH",
            "SATUAN",
            "NILAI ({symbol})",
            "HARGA",
            "TANGGAL HARGA",
            "LAJU/TAHUN (%)",
            "HARGA BELI",
            "TANGGAL BELI",
            "DITAMBAHKAN",
            "DITUTUP",
            "CATATAN YOSAN",
        ),
        owned="Dimiliki",
        owed="Utang",
        gram="gram",
        estimate="perkiraan ({rate}%/thn)",
        stale="harga {days} hari lalu",
        no_price="belum ada harga",
        assets="ASET",
        debts="UTANG",
        value_heading="NILAI ({symbol})",
        share_heading="PORSI",
        total="TOTAL {block}",
        liquid="LIKUID",
        non_liquid="NON-LIKUID",
        net_worth="KEKAYAAN BERSIH",
        net_worth_note="Dimiliki dikurangi utang",
        indicators="Indikator",
        debt_ratio="Rasio utang terhadap aset",
        liquid_share="Porsi aset likuid",
        figures_only="Likuid: {kinds}. Angka saja, bukan saran.",
        figures_only_plain="Angka saja, bukan saran.",
        excluded="Tidak termasuk: {count} aset belum ada harga",
        metals_credit="Harga emas & perak: goldprice.dev",
        rates_credit="Kurs: Frankfurter",
    ),
    SheetLanguage.EN: SheetWords(
        locale="en_US",
        separator=",",
        decimal_mark=".",
        date_pattern="d mmm yyyy",
        months=("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"),
        when="{day} {month} {year} {time}",
        list_separator=", ",
        summary_tab="Summary",
        holdings_tab="Assets & Debts",
        summary_title="Net Worth Summary",
        updated="Updated by Yosan: {when}",
        stopped="Yosan stopped updating this sheet on {day} {month} {year}",
        how_to_change="Change your assets on Telegram, WhatsApp or the web.",
        headers=(
            "KIND",
            "NAME",
            "DESCRIPTION",
            "OWNED/OWED",
            "AMOUNT",
            "UNIT",
            "VALUE ({symbol})",
            "PRICE",
            "PRICE DATE",
            "RATE/YR (%)",
            "PURCHASE PRICE",
            "PURCHASE DATE",
            "ADDED",
            "CLOSED",
            "YOSAN'S NOTE",
        ),
        owned="Owned",
        owed="Owed",
        gram="gram",
        estimate="estimate ({rate}%/yr)",
        stale="price {days} days old",
        no_price="no price yet",
        assets="ASSETS",
        debts="DEBTS",
        value_heading="VALUE ({symbol})",
        share_heading="SHARE",
        total="TOTAL {block}",
        liquid="LIQUID",
        non_liquid="NON-LIQUID",
        net_worth="NET WORTH",
        net_worth_note="Owned minus owed",
        indicators="Indicators",
        debt_ratio="Debt to assets",
        liquid_share="Liquid share of assets",
        figures_only="Liquid: {kinds}. Figures only, not advice.",
        figures_only_plain="Figures only, not advice.",
        excluded="Not included: {count} assets with no price yet",
        metals_credit="Gold & silver prices: goldprice.dev",
        rates_credit="Exchange rates: Frankfurter",
    ),
    SheetLanguage.JA: SheetWords(
        locale="ja_JP",
        separator=",",
        decimal_mark=".",
        date_pattern="yyyy/m/d",
        months=("1", "2", "3", "4", "5", "6", "7", "8", "9", "10", "11", "12"),
        when="{year}年{month}月{day}日 {time}",
        list_separator="、",
        summary_tab="概要",
        holdings_tab="資産と負債",
        summary_title="純資産の概要",
        updated="Yosanが更新: {when}",
        stopped="Yosanは{year}年{month}月{day}日にこのシートの更新を停止しました",
        how_to_change="資産の変更はTelegram、WhatsApp、ウェブで。",
        headers=(
            "種類",
            "名前",
            "説明",
            "区分",
            "数量",
            "単位",
            "評価額 ({symbol})",
            "単価",
            "価格日",
            "年率 (%)",
            "購入価格",
            "購入日",
            "追加日",
            "終了日",
            "YOSANの注記",
        ),
        owned="資産",
        owed="負債",
        gram="グラム",
        estimate="推定（年{rate}%）",
        stale="{days}日前の価格",
        no_price="価格未取得",
        assets="資産",
        debts="負債",
        value_heading="評価額 ({symbol})",
        share_heading="割合",
        total="{block}合計",
        liquid="流動資産",
        non_liquid="非流動資産",
        net_worth="純資産",
        net_worth_note="資産から負債を引いた額",
        indicators="指標",
        debt_ratio="資産に対する負債の比率",
        liquid_share="流動資産の割合",
        figures_only="流動資産: {kinds}。数字のみで、助言ではありません。",
        figures_only_plain="数字のみで、助言ではありません。",
        excluded="未算入: 価格未取得の資産 {count} 件",
        metals_credit="金・銀の価格: goldprice.dev",
        rates_credit="為替レート: Frankfurter",
    ),
}
