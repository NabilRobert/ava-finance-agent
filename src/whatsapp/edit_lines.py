"""What WhatsApp says while a draft is edited after "ubah" (D109), in Indonesian, English
and Japanese. Telegram edits with buttons; these lines carry the typed form of them. What
both chats say (the card, an amount or name Yosan couldn't read, a new category made) comes
from the bot's lines. One record per language, every field filled.
"""

from dataclasses import dataclass
from typing import Final

from bot.language import Language


@dataclass(frozen=True)
class EditLines:
    ask: str  # {cancel}: what to send, in the card's order; the category list follows
    categories: str  # the heading of the numbered list
    new_category: str  # under the list: how to name a new one
    empty_name: str  # "1" with no name
    no_category: str  # "3" with nothing after it; the list follows
    off_list: str  # {number}: not on the list; the list follows
    not_read: str  # {cancel}
    offer_category: str  # {name} {yes}: not a category yet
    unchanged: str  # above the card, after {cancel} during an edit
    still_open: str  # {yes}: under the card after each applied change; the edit stays open


ID: Final = EditLines(
    ask=(
        "Apa yang mau diubah? Balas sesuai urutan kartu:\n"
        "*1* nama, misalnya *1 mcdonalds*\n"
        "*2* jumlah, misalnya *35rb*\n"
        "*3* kategori, nama atau nomornya, misalnya *3 makan* atau *3 2*\n"
        "Atau sekaligus: *kopi latte 25rb makan*. Balas *{cancel}* kalau tidak jadi."
    ),
    categories="Kategori:",
    new_category="➕ Kategori baru: *3* lalu namanya",
    empty_name="Tulis nama barunya setelah 1, misalnya *1 mcdonalds*.",
    no_category="Tulis kategorinya setelah 3, nama atau nomornya.",
    off_list="Tidak ada kategori nomor {number}.",
    not_read=(
        "Aku tidak bisa membacanya sebagai perubahan. Misalnya *1 mcdonalds*, *35rb*, "
        "*3 makan* atau *kopi latte 25rb makan*. Balas *{cancel}* kalau tidak jadi."
    ),
    offer_category=(
        "Belum ada kategori *{name}*. Balas *{yes}* untuk membuatnya dan memasukkan catatan "
        "ini ke sana, atau kirim *3* dan nama lain."
    ),
    unchanged="Tidak ada yang diubah:",
    still_open="✏️ Masih bisa diubah lagi dengan *1*, *2* atau *3*. Kirim *{yes}* untuk simpan.",
)

EN: Final = EditLines(
    ask=(
        "What should change? Reply in the card's order:\n"
        "*1* the name, for example *1 mcdonalds*\n"
        "*2* the amount, for example *35rb*\n"
        "*3* the category, by name or number, for example *3 makan* or *3 2*\n"
        "Or all at once: *kopi latte 25rb makan*. Reply *{cancel}* to leave it as it is."
    ),
    categories="Categories:",
    new_category="➕ New category: *3* and its name",
    empty_name="Write the new name after 1, for example *1 mcdonalds*.",
    no_category="Write the category after 3, by name or number.",
    off_list="There's no category {number}.",
    not_read=(
        "I couldn't read that as a change. For example *1 mcdonalds*, *35rb*, *3 makan* or "
        "*kopi latte 25rb makan*. Reply *{cancel}* to leave it as it is."
    ),
    offer_category=(
        "There's no category *{name}* yet. Reply *{yes}* to make it and put this entry in it, "
        "or send *3* and another name."
    ),
    unchanged="Nothing changed:",
    still_open="✏️ Still editing: send *1*, *2* or *3* to change more. Send *{yes}* to save.",
)

JA: Final = EditLines(
    ask=(
        "何を変えますか？カードの順に返信してください：\n"
        "*1* 名前（例：*1 mcdonalds*）\n"
        "*2* 金額（例：*35rb*）\n"
        "*3* カテゴリー、名前か番号で（例：*3 makan*、*3 2*）\n"
        "まとめても送れます：*kopi latte 25rb makan*。やめるときは *{cancel}*。"
    ),
    categories="カテゴリー：",
    new_category="➕ 新しいカテゴリー：*3* と名前",
    empty_name="1 のあとに新しい名前を書いてください（例：*1 mcdonalds*）。",
    no_category="3 のあとにカテゴリーを名前か番号で書いてください。",
    off_list="{number} 番のカテゴリーはありません。",
    not_read=(
        "変更として読み取れませんでした。例：*1 mcdonalds*、*35rb*、*3 makan*、"
        "*kopi latte 25rb makan*。やめるときは *{cancel}*。"
    ),
    offer_category=(
        "「{name}」というカテゴリーはまだありません。作ってこの記録を入れるなら *{yes}*、"
        "別の名前なら *3* と名前を送ってください。"
    ),
    unchanged="何も変えていません：",
    still_open="✏️ まだ変更できます（*1*・*2*・*3*）。保存するなら *{yes}* を送ってください。",
)

EDIT_LINES: Final[dict[Language, EditLines]] = {"id": ID, "en": EN, "ja": JA}
