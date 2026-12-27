"""What WhatsApp says about assets where Telegram has a button (D119), in Indonesian, English
and Japanese. What both chats say (the card, the total, every refusal) comes from
bot/asset_lines.py. One record per language, every field filled.
"""

from dataclasses import dataclass
from typing import Final

from bot.language import Language


@dataclass(frozen=True)
class WhatsAppAssetLines:
    switch_on_ask: str  # {yes} {cancel}: under the notice
    switch_off_hint: str  # {off}: under the total
    leave_on: str  # {cancel}: under "keep your holdings, or delete them?"
    still_on: str  # after {cancel} while switching off
    go_on: str  # {yes} {cancel}: under what deleting means
    will_delete: str  # {date} {undo}
    deletion_reminder: str  # {date} {undo}: with their next reply, the day before
    kinds: str  # the heading of the numbered kinds
    new_kind: str  # under them, after "ubah": how to name a new one
    change_ask: str  # {cancel}: after "ubah"; the kinds follow
    kind_ask: str  # {cancel}: the card misses its kind; the kinds follow
    change_not_read: str  # {cancel}
    off_list: str  # {number}
    offer_kind: str  # {name} {yes}: not a kind yet
    not_this_side: str  # the name is a fixed kind's of the other side
    unchanged: str  # above the card, after {cancel} during a change


ID: Final = WhatsAppAssetLines(
    switch_on_ask="Nyalakan aset? Balas *{yes}* untuk menyalakan, *{cancel}* kalau nanti saja.",
    switch_off_hint="Kirim *{off}* untuk mematikan aset atau menghapus asetmu.",
    leave_on="Balas dengan nomornya, atau *{cancel}* kalau aset tetap menyala.",
    still_on="Tidak ada yang berubah: aset tetap menyala.",
    go_on="Balas *{yes}* untuk lanjut, *{cancel}* kalau tidak jadi.",
    will_delete=(
        "Aset mati. Asetmu akan dihapus pada {date}. Berubah pikiran? Kirim *{undo}* sebelum itu."
    ),
    deletion_reminder=(
        "Pada {date} Yosan menghapus asetmu, sesuai permintaanmu. "
        "Kirim *{undo}* untuk menyimpannya."
    ),
    kinds="Jenis:",
    new_kind="➕ Jenis baru: *1* lalu namanya",
    change_ask=(
        "Apa yang mau diubah?\n"
        "*1* jenis, nama atau nomornya, misalnya *1 2*\n"
        "*2* keterangan, misalnya *2 rumah di Bandung*\n"
        "Untuk nama atau jumlah, tulis lagi asetnya. Balas *{cancel}* kalau tidak jadi."
    ),
    kind_ask="Balas dengan nomor atau namanya, atau *{cancel}* untuk batal.",
    change_not_read=(
        "Aku tidak bisa membacanya sebagai perubahan. Misalnya *1 2* atau "
        "*2 rumah di Bandung*. Balas *{cancel}* kalau tidak jadi."
    ),
    off_list="Tidak ada jenis nomor {number}.",
    offer_kind=(
        "Belum ada jenis *{name}*. Balas *{yes}* untuk membuatnya dan memakainya di sini, "
        "atau kirim *1* dan nama lain."
    ),
    not_this_side="Nama itu jenis bawaan Yosan untuk sisi lain. Kirim *1* dan nama lain.",
    unchanged="Tidak ada yang diubah:",
)

EN: Final = WhatsAppAssetLines(
    switch_on_ask="Switch assets on? Reply *{yes}* to switch them on, *{cancel}* for not now.",
    switch_off_hint="Send *{off}* to switch assets off or delete your holdings.",
    leave_on="Reply with its number, or *{cancel}* to leave assets on.",
    still_on="Nothing changed: assets are still on.",
    go_on="Reply *{yes}* to go on, *{cancel}* to stop.",
    will_delete=(
        "Assets are off. Your holdings will be deleted on {date}. "
        "Changed your mind? Send *{undo}* before then."
    ),
    deletion_reminder=(
        "On {date}, Yosan deletes your holdings, as you asked. Send *{undo}* to keep them."
    ),
    kinds="Kinds:",
    new_kind="➕ New kind: *1* and its name",
    change_ask=(
        "What should change?\n"
        "*1* the kind, by name or number, for example *1 2*\n"
        "*2* the description, for example *2 house in Bandung*\n"
        "For the name or amount, write the holding again. Reply *{cancel}* to leave it as it is."
    ),
    kind_ask="Reply with its number or name, or *{cancel}* to drop it.",
    change_not_read=(
        "I couldn't read that as a change. For example *1 2* or *2 house in Bandung*. "
        "Reply *{cancel}* to leave it as it is."
    ),
    off_list="There's no kind {number}.",
    offer_kind=(
        "There's no kind *{name}* yet. Reply *{yes}* to make it and use it here, or send *1* "
        "and another name."
    ),
    not_this_side="That's one of Yosan's own kinds, for the other side. Send *1* and another name.",
    unchanged="Nothing changed:",
)

JA: Final = WhatsAppAssetLines(
    switch_on_ask="資産をオンにしますか？オンにするなら *{yes}*、今はしないなら *{cancel}*。",
    switch_off_hint="資産をオフにする、または記録を削除するには *{off}* と送ってください。",
    leave_on="番号で返信してください。オンのままにするなら *{cancel}*。",
    still_on="何も変えていません。資産はオンのままです。",
    go_on="続けるなら *{yes}*、やめるなら *{cancel}* と返信してください。",
    will_delete=(
        "資産をオフにしました。{date}に記録が削除されます。"
        "気が変わったら、それまでに *{undo}* と送ってください。"
    ),
    deletion_reminder=(
        "{date}に、ご希望どおり資産の記録を削除します。残すには *{undo}* と送ってください。"
    ),
    kinds="種類：",
    new_kind="➕ 新しい種類：*1* と名前",
    change_ask=(
        "何を変えますか？\n"
        "*1* 種類、名前か番号で（例：*1 2*）\n"
        "*2* 説明（例：*2 札幌の家*）\n"
        "名前や量は、資産をもう一度書いてください。やめるときは *{cancel}*。"
    ),
    kind_ask="番号か名前で返信してください。取り消しは *{cancel}*。",
    change_not_read=(
        "変更として読み取れませんでした。例：*1 2*、*2 札幌の家*。やめるときは *{cancel}*。"
    ),
    off_list="{number} 番の種類はありません。",
    offer_kind=(
        "「{name}」という種類はまだありません。作ってここで使うなら *{yes}*、別の名前なら "
        "*1* と名前を送ってください。"
    ),
    not_this_side=(
        "それは反対側（資産か負債）の Yosan の標準の種類です。*1* と別の名前を送ってください。"
    ),
    unchanged="何も変えていません：",
)

WHATSAPP_ASSET_LINES: Final[dict[Language, WhatsAppAssetLines]] = {"id": ID, "en": EN, "ja": JA}
