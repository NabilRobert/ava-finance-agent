"""What the bot says about people's own asset kinds (D61), in English, Indonesian and
Japanese: the 🏷️ list's "➕" button and the exchange that names a new kind.

Kept apart from bot/asset_lines.py, as bot/category_lines.py is for categories; one record
per language, every field filled. `{name}` is the kind as Yosan stored it (capitalised).
"""

from dataclasses import dataclass

from aiogram.types import User

from bot.language import Language, language_of


@dataclass(frozen=True)
class KindLines:
    new_button: str
    ask_name: str
    made: str  # {name}
    picked_existing: str  # {name}: the person already has it, so the draft takes it
    is_fixed: str  # the name is a fixed kind's: pick that one from the buttons
    too_many: str
    bad_name: str
    not_fitting: str  # the draft is in grams, or the kind is gone or of the other side
    gone: str


EN = KindLines(
    new_button="➕ New kind",
    ask_name="What's the new kind called? For example “Stocks” or “Crypto”.",
    made="✅ New kind {name}. Here's the holding in it:",
    picked_existing="You already have {name}, so the holding goes there:",
    is_fixed="That's one of Yosan's own kinds: tap 🏷️ and pick it.",
    too_many="You have the most kinds there can be. Change them on the web's Account page.",
    bad_name="Send the name as text, up to 40 characters, with no card or account number.",
    not_fitting="That kind doesn't fit this holding: your own kinds are counted in money.",
    gone="These buttons are old. Tap 🏷️ again.",
)

ID = KindLines(
    new_button="➕ Jenis baru",
    ask_name="Nama jenis barunya? Misalnya “Saham” atau “Kripto”.",
    made="✅ Jenis baru {name}. Ini asetnya di sana:",
    picked_existing="Jenis {name} sudah ada, jadi asetnya masuk ke sana:",
    is_fixed="Itu jenis bawaan Yosan: ketuk 🏷️ dan pilih jenisnya.",
    too_many="Jenis asetmu sudah mencapai batas. Ubah di halaman Akun di web.",
    bad_name=(
        "Kirim namanya sebagai teks, paling banyak 40 karakter, tanpa nomor kartu atau rekening."
    ),
    not_fitting="Jenis itu tidak cocok untuk aset ini: jenis buatanmu dihitung dalam uang.",
    gone="Tombol ini sudah lama. Ketuk 🏷️ lagi.",
)

JA = KindLines(
    new_button="➕ 新しい種類",
    ask_name="新しい種類の名前は？ 例：「株」「暗号資産」",
    made="✅ 新しい種類「{name}」です。資産はこちら：",
    picked_existing="「{name}」はすでにあるので、資産をそこに入れます：",
    is_fixed="それは Yosan の標準の種類です。🏷️ をタップして選んでください。",
    too_many="種類は上限まで作成済みです。Web のアカウントページで変更できます。",
    bad_name="名前を40文字までのテキストで送ってください（カード番号や口座番号は不可）。",
    not_fitting="その種類はこの資産に合いません。自分で作った種類はお金で数えます。",
    gone="古いボタンです。もう一度 🏷️ をタップしてください。",
)

KIND_LINES: dict[Language, KindLines] = {"en": EN, "id": ID, "ja": JA}


def kind_lines_for(who: User | None) -> KindLines:
    return KIND_LINES[language_of(who)]
