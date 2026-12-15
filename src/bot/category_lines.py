"""What the bot says about people's own categories (D60), in English, Indonesian and
Japanese: the 🏷️ list's "➕" button and the exchange that names a new category.

Kept apart from bot/lines.py; one record per language, every field filled. `{name}` is the
category as Yosan stored it (capitalised).
"""

from dataclasses import dataclass

from aiogram.types import User

from bot.language import language_of


@dataclass(frozen=True)
class CategoryLines:
    new_button: str
    ask_name: str
    made: str  # {name}
    filed_existing: str  # {name}: the name was taken, so the draft goes there
    other_side: str  # the name is a category of the other side: spending or income
    too_many: str
    bad_name: str
    gone: str


EN = CategoryLines(
    new_button="➕ New category",
    ask_name="What's the new category called?",
    made="✅ New category {name}. Here's the entry in it:",
    filed_existing="You already have {name}, so the entry goes there:",
    other_side="That name is a category for the other side, spending or income. Send another.",
    too_many="You have the most categories there can be. Change them on the web's Account page.",
    bad_name="Send the name as text, up to 40 characters, with no card or account number.",
    gone="These buttons are old. Tap 🏷️ again.",
)

ID = CategoryLines(
    new_button="➕ Kategori baru",
    ask_name="Nama kategori barunya?",
    made="✅ Kategori baru {name}. Ini catatannya di sana:",
    filed_existing="Kategori {name} sudah ada, jadi catatannya masuk ke sana:",
    other_side=(
        "Nama itu sudah dipakai kategori sisi lain, pengeluaran atau pemasukan. Kirim nama lain."
    ),
    too_many="Kategorimu sudah mencapai batas. Ubah di halaman Akun di web.",
    bad_name=(
        "Kirim namanya sebagai teks, paling banyak 40 karakter, tanpa nomor kartu atau rekening."
    ),
    gone="Tombol ini sudah lama. Ketuk 🏷️ lagi.",
)

JA = CategoryLines(
    new_button="➕ 新しいカテゴリー",
    ask_name="新しいカテゴリーの名前は？",
    made="✅ 新しいカテゴリー「{name}」です。記録はこちら：",
    filed_existing="「{name}」はすでにあるので、記録をそこに入れます：",
    other_side="その名前は反対側（支出または収入）のカテゴリーです。別の名前を送ってください。",
    too_many="カテゴリーは上限まで作成済みです。Web のアカウントページで変更できます。",
    bad_name="名前を40文字までのテキストで送ってください（カード番号や口座番号は不可）。",
    gone="古いボタンです。もう一度 🏷️ をタップしてください。",
)

CATEGORY_LINES = {"en": EN, "id": ID, "ja": JA}


def category_lines_for(who: User | None) -> CategoryLines:
    return CATEGORY_LINES[language_of(who)]
