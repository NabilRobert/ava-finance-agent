"""What the bot says about assets (D51, D55, D58), in English, Indonesian and Japanese.

Kept apart from bot/lines.py (the rest of the bot's words): one record per language, every
field filled, so a line missing from one fails the type check. Lines with `{slots}` are
filled in by bot/asset_cards.py. The fixed kinds' names are Yosan's own list
(src/ava/holdings/kind_names.py), which a person's own kind may not take (D61).
"""

from dataclasses import dataclass

from aiogram.types import User

from ava.holdings.kind_names import FIXED_KIND_NAMES
from bot.language import Language, language_of


@dataclass(frozen=True)
class AssetLines:
    switch_on: str
    not_now: str
    switched_on: str
    not_now_reply: str
    nothing_saved: str  # {spending}: said no to the notice shown for a holding (D119)
    title: str
    owned: str
    owed: str
    net: str
    nothing_yet: str
    no_price: str
    excluded: str  # {count}
    more_holdings: str  # {count}: left out of /aset's one message, too many to fit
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
    describe_button: str
    ask_description: str
    bad_description: str  # {limit}
    saved: str
    dropped: str
    gone: str  # expired, dropped, or saved by a double tap: it must be true of each
    too_many: str
    other_unit: str
    assets_off: str  # Yosan refused: assets were switched off since the card was shown
    photo_not_kept: str  # a photo came with a holding, which keeps none
    others_left_out: str  # the message named more holdings: each follows on a line of its own
    spend_or_hold: str
    spending_button: str
    holding_button: str
    kinds: dict[str, str]
    kind_twin: str  # {name}: Yosan's kind, when one of the person's own has its name


EN = AssetLines(
    switch_on="Switch assets on",
    not_now="Not now",
    switched_on="Assets are on. Write what you have, like “gold 10 gram” or “savings 25jt”.",
    not_now_reply="OK. Type /aset any time.",
    nothing_saved=(
        "OK, nothing was saved. To record it as spending, send it again and choose {spending}."
    ),
    title="Your net worth",
    owned="Owned",
    owed="Owed",
    net="Net",
    nothing_yet="No holdings yet. Write one, like “gold 10 gram” or “debt 2jt”.",
    no_price="no price yet",
    excluded="Not counting {count} with no price yet.",
    more_holdings="…and {count} more. See them all on the web app: /web",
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
    describe_button="✏️ Description",
    ask_description="Write the description, like “house in Bandung, bought with KPR”.",
    bad_description="Send the description as text, up to {limit} characters.",
    saved="Saved.",
    dropped="Cancelled.",
    gone="This draft is gone. If it wasn't saved, write it again.",
    too_many="You have 100 holdings, the most there can be.",
    other_unit="That holding is counted in another unit. Write the amount in its unit.",
    assets_off="Assets aren't on yet. Switch them on with /aset first.",
    photo_not_kept="The photo isn't kept: holdings have no photos.",
    others_left_out="This card holds one asset. The rest isn't recorded yet: save this one first, "
    "then send each on its own.",
    spend_or_hold="Is this spending, or something you own?",
    spending_button="💸 Spending",
    holding_button="🏦 Holding",
    kinds=FIXED_KIND_NAMES["en"],
    kind_twin="{name} (Yosan)",
)

ID = AssetLines(
    switch_on="Nyalakan aset",
    not_now="Nanti saja",
    switched_on=(
        "Aset menyala. Tulis yang kamu punya, misalnya “emas 10 gram” atau “tabungan 25jt”."
    ),
    not_now_reply="Oke. Ketik /aset kapan saja.",
    nothing_saved=(
        "Oke, tidak ada yang disimpan. Untuk mencatatnya sebagai pengeluaran, kirim lagi "
        "dan pilih {spending}."
    ),
    title="Kekayaan bersihmu",
    owned="Dimiliki",
    owed="Utang",
    net="Bersih",
    nothing_yet="Belum ada aset. Tulis misalnya “emas 10 gram” atau “hutang 2jt”.",
    no_price="belum ada harga",
    excluded="Tanpa {count} aset yang belum ada harganya.",
    more_holdings="…dan {count} lainnya. Lihat semuanya di aplikasi web: /web",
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
    describe_button="✏️ Keterangan",
    ask_description="Tulis keterangannya, misalnya “rumah di Bandung, dibeli dengan KPR”.",
    bad_description="Kirim keterangannya sebagai teks, paling banyak {limit} karakter.",
    saved="Tersimpan.",
    dropped="Dibatalkan.",
    gone="Draf ini sudah tidak ada. Kalau belum tersimpan, tulis lagi.",
    too_many="Sudah ada 100 aset, batasnya.",
    other_unit="Aset itu dihitung dalam satuan lain. Tulis jumlahnya dalam satuannya.",
    assets_off="Aset belum aktif. Nyalakan di /aset dulu.",
    photo_not_kept="Fotonya tidak disimpan: aset tidak punya foto.",
    others_left_out="Kartu ini hanya untuk satu aset. Sisanya belum dicatat: simpan yang ini dulu, "
    "lalu kirim satu per satu.",
    spend_or_hold="Ini pengeluaran, atau sesuatu yang kamu punya?",
    spending_button="💸 Pengeluaran",
    holding_button="🏦 Aset",
    kinds=FIXED_KIND_NAMES["id"],
    kind_twin="{name} (Yosan)",
)

JA = AssetLines(
    switch_on="資産をオンにする",
    not_now="今はしない",
    switched_on="資産がオンになりました。「金 10グラム」「貯金 ¥1200000」のように書いてください。",
    not_now_reply="わかりました。いつでも /aset と入力してください。",
    nothing_saved=(
        "わかりました。何も保存していません。支出として記録するには、もう一度送って {spending} を"
        "選んでください。"
    ),
    title="あなたの純資産",
    owned="資産",
    owed="負債",
    net="純資産",
    nothing_yet="まだ資産がありません。「金 10グラム」「借金 ¥500000」のように書いてください。",
    no_price="価格なし",
    excluded="価格のない{count}件は含みません。",
    more_holdings="…ほか{count}件。すべてはウェブアプリで見られます: /web",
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
    describe_button="✏️ 説明",
    ask_description="説明を書いてください。例：「札幌の家、住宅ローンで購入」",
    bad_description="説明は{limit}文字までのテキストで送ってください。",
    saved="保存しました。",
    dropped="取り消しました。",
    gone="この下書きはもうありません。保存されていなければ、もう一度書いてください。",
    too_many="資産は100件までです。",
    other_unit="その資産は別の単位で記録されています。その単位で書いてください。",
    assets_off="資産はまだオンになっていません。先に /aset でオンにしてください。",
    photo_not_kept="写真は保存されません。資産には写真をつけられません。",
    others_left_out="This card holds one asset. The rest isn't recorded yet: save this one first, "
    "then send each on its own.",
    spend_or_hold="これは支出ですか、それとも持っているものですか？",
    spending_button="💸 支出",
    holding_button="🏦 資産",
    kinds=FIXED_KIND_NAMES["ja"],
    kind_twin="{name}（Yosan）",
)

ASSET_LINES: dict[Language, AssetLines] = {"en": EN, "id": ID, "ja": JA}


def asset_lines_for(who: User | None) -> AssetLines:
    return ASSET_LINES[language_of(who)]
