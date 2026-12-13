"""What the bot says about assets (D51, D55, D58), in English, Indonesian and Japanese.

Kept apart from bot/lines.py (the rest of the bot's words): one record per language, every
field filled, so a line missing from one fails the type check. Lines with `{slots}` are
filled in by bot/asset_cards.py.
"""

from dataclasses import dataclass

from aiogram.types import User

from bot.language import Language, language_of


@dataclass(frozen=True)
class AssetLines:
    switch_on: str
    not_now: str
    switched_on: str
    not_now_reply: str
    title: str
    owned: str
    owed: str
    net: str
    nothing_yet: str
    no_price: str
    excluded: str  # {count}
    estimate: str  # {rate}
    stale: str  # {days}
    price_credit: str
    save_question: str
    update_question: str  # {name}
    which_kind: str
    which_holding: str
    needs_amount: str
    save_button: str
    kind_button: str
    drop_button: str
    saved: str
    dropped: str
    gone: str
    too_many: str
    spend_or_hold: str
    spending_button: str
    holding_button: str
    kinds: dict[str, str]


EN = AssetLines(
    switch_on="Switch assets on",
    not_now="Not now",
    switched_on="Assets are on. Write what you have, like “gold 10 gram” or “savings 25jt”.",
    not_now_reply="OK. Type /aset any time.",
    title="Your net worth",
    owned="Owned",
    owed="Owed",
    net="Net",
    nothing_yet="No holdings yet. Write one, like “gold 10 gram” or “debt 2jt”.",
    no_price="no price yet",
    excluded="Not counting {count} with no price yet.",
    estimate="estimate, {rate}%/yr",
    stale="price from {days} days ago",
    price_credit="Prices: goldprice.dev",
    save_question="Save this holding?",
    update_question="Update {name}?",
    which_kind="What kind is it?",
    which_holding="Which one?",
    needs_amount="Write it again with the amount, like “gold 10 gram” or “land 300jt”.",
    save_button="✅ Save",
    kind_button="🏷️ Kind",
    drop_button="❌ Cancel",
    saved="Saved.",
    dropped="Cancelled.",
    gone="This draft is gone.",
    too_many="You have 100 holdings, the most there can be.",
    spend_or_hold="Is this spending, or something you own?",
    spending_button="💸 Spending",
    holding_button="🏦 Holding",
    kinds={
        "cash": "Cash",
        "savings": "Savings",
        "e_wallet": "E-wallet",
        "foreign_currency": "Foreign currency",
        "gold": "Gold",
        "silver": "Silver",
        "property": "Property",
        "vehicle": "Vehicle",
        "owed_to_me": "Owed to me",
        "loan": "Loan or debt",
        "other": "Other",
    },
)

ID = AssetLines(
    switch_on="Nyalakan aset",
    not_now="Nanti saja",
    switched_on=(
        "Aset menyala. Tulis yang kamu punya, misalnya “emas 10 gram” atau “tabungan 25jt”."
    ),
    not_now_reply="Oke. Ketik /aset kapan saja.",
    title="Kekayaan bersihmu",
    owned="Dimiliki",
    owed="Utang",
    net="Bersih",
    nothing_yet="Belum ada aset. Tulis misalnya “emas 10 gram” atau “hutang 2jt”.",
    no_price="belum ada harga",
    excluded="Tanpa {count} aset yang belum ada harganya.",
    estimate="perkiraan {rate}%/thn",
    stale="harga {days} hari lalu",
    price_credit="Harga: goldprice.dev",
    save_question="Simpan aset ini?",
    update_question="Perbarui {name}?",
    which_kind="Ini jenis apa?",
    which_holding="Yang mana?",
    needs_amount="Tulis lagi dengan jumlahnya, misalnya “emas 10 gram” atau “tanah 300jt”.",
    save_button="✅ Simpan",
    kind_button="🏷️ Jenis",
    drop_button="❌ Batal",
    saved="Tersimpan.",
    dropped="Dibatalkan.",
    gone="Draf ini sudah tidak ada.",
    too_many="Sudah ada 100 aset, batasnya.",
    spend_or_hold="Ini pengeluaran, atau sesuatu yang kamu punya?",
    spending_button="💸 Pengeluaran",
    holding_button="🏦 Aset",
    kinds={
        "cash": "Uang tunai",
        "savings": "Tabungan",
        "e_wallet": "Dompet digital",
        "foreign_currency": "Mata uang asing",
        "gold": "Emas",
        "silver": "Perak",
        "property": "Properti",
        "vehicle": "Kendaraan",
        "owed_to_me": "Piutang",
        "loan": "Utang",
        "other": "Lainnya",
    },
)

JA = AssetLines(
    switch_on="資産をオンにする",
    not_now="今はしない",
    switched_on="資産がオンになりました。「金 10グラム」「貯金 ¥1200000」のように書いてください。",
    not_now_reply="わかりました。いつでも /aset と入力してください。",
    title="あなたの純資産",
    owned="資産",
    owed="負債",
    net="純資産",
    nothing_yet="まだ資産がありません。「金 10グラム」「借金 ¥500000」のように書いてください。",
    no_price="価格なし",
    excluded="価格のない{count}件は含みません。",
    estimate="見込み 年{rate}%",
    stale="{days}日前の価格",
    price_credit="価格: goldprice.dev",
    save_question="この資産を保存しますか？",
    update_question="{name}を更新しますか？",
    which_kind="種類は？",
    which_holding="どれですか？",
    needs_amount="量を入れてもう一度書いてください。例：「金 10グラム」",
    save_button="✅ 保存",
    kind_button="🏷️ 種類",
    drop_button="❌ 取消",
    saved="保存しました。",
    dropped="取り消しました。",
    gone="この下書きはもうありません。",
    too_many="資産は100件までです。",
    spend_or_hold="これは支出ですか、それとも持っているものですか？",
    spending_button="💸 支出",
    holding_button="🏦 資産",
    kinds={
        "cash": "現金",
        "savings": "預貯金",
        "e_wallet": "電子マネー",
        "foreign_currency": "外貨",
        "gold": "金",
        "silver": "銀",
        "property": "不動産",
        "vehicle": "乗り物",
        "owed_to_me": "貸したお金",
        "loan": "借金",
        "other": "その他",
    },
)

ASSET_LINES: dict[Language, AssetLines] = {"en": EN, "id": ID, "ja": JA}


def asset_lines_for(who: User | None) -> AssetLines:
    return ASSET_LINES[language_of(who)]
