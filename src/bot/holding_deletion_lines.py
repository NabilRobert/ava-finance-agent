"""What the bot says when someone switches assets off or deletes their holdings (D57), in
English, Indonesian and Japanese.

Kept apart from bot/asset_lines.py so each file stays small; one record per language, every
field filled. `{slots}` are filled in by bot/holding_deletion.py: `{date}` is a day label
("Tue 16 Dec"), `{count}` the number of holdings, `{since}` the day the first was added.
"""

from dataclasses import dataclass

from aiogram.types import User

from ava.parsing.typed_words import normal_word
from bot.language import language_of


@dataclass(frozen=True)
class DeletionLines:
    switch_off_button: str
    keep_or_delete: str
    keep_button: str  # also the warning's safe default (step 2)
    delete_button: str
    switched_off: str
    nothing_to_delete: str
    explanation: str  # {count} {since} {date}: step 1, with the person's own numbers
    continue_button: str
    warning: str  # step 2
    delete_anyway_button: str
    type_word: str  # {word}: step 3
    word: str
    wrong_word: str  # {word}
    will_delete: str  # {date}: step 4
    undo_button: str
    undone: str
    too_late: str
    reminder: str  # {date}: step 5


EN = DeletionLines(
    switch_off_button="Switch assets off",
    keep_or_delete="Switch assets off. Keep your holdings, or delete them?",
    keep_button="Keep my holdings",
    delete_button="Delete my holdings",
    switched_off="Assets are off and your holdings are kept. /aset switches them back on.",
    nothing_to_delete="Assets are off. There were no holdings to delete.",
    explanation=(
        "If you go on, your {count} holdings, added since {since}, and all their history "
        "will be deleted on {date}. Your entries, receipts and account stay.\n\n"
        "After {date} they can't be brought back, and they leave the backups within 7 days.\n\n"
        "To keep a copy, download it first: type /web and use “Export data” on the Account page."
    ),
    continue_button="Continue",
    warning="Are you sure? Once deleted, your holdings are gone for good.",
    delete_anyway_button="Delete them",
    type_word="To confirm, type {word}.",
    word="DELETE",
    wrong_word="That wasn't {word}, so nothing was deleted.",
    will_delete=(
        "Assets are off. Your holdings will be deleted on {date}. "
        "Changed your mind? Tap Undo before then."
    ),
    undo_button="↩️ Undo",
    undone="Undone: your holdings stay. Assets are still off; /aset switches them back on.",
    too_late="Too late to undo: your holdings have been deleted.",
    reminder="Tomorrow, {date}, Yosan deletes your holdings, as you asked. Tap Undo to keep them.",
)

ID = DeletionLines(
    switch_off_button="Matikan aset",
    keep_or_delete="Matikan aset. Simpan asetmu, atau hapus?",
    keep_button="Simpan asetku",
    delete_button="Hapus asetku",
    switched_off="Aset mati dan asetmu tetap disimpan. Ketik /aset untuk menyalakannya lagi.",
    nothing_to_delete="Aset mati. Tidak ada aset yang perlu dihapus.",
    explanation=(
        "Kalau lanjut, {count} asetmu, yang dicatat sejak {since}, beserta seluruh riwayatnya "
        "akan dihapus pada {date}. Catatan, struk dan akunmu tetap ada.\n\n"
        "Setelah {date} aset itu tidak bisa dikembalikan, dan hilang dari cadangan dalam "
        "7 hari.\n\n"
        "Untuk menyimpan salinannya, unduh dulu: ketik /web lalu pakai “Ekspor data” "
        "di halaman Akun."
    ),
    continue_button="Lanjut",
    warning="Yakin? Setelah dihapus, asetmu hilang untuk selamanya.",
    delete_anyway_button="Hapus saja",
    type_word="Untuk memastikan, ketik {word}.",
    word="HAPUS",
    wrong_word="Itu bukan {word}, jadi tidak ada yang dihapus.",
    will_delete=(
        "Aset mati. Asetmu akan dihapus pada {date}. Berubah pikiran? Ketuk Urungkan sebelum itu."
    ),
    undo_button="↩️ Urungkan",
    undone="Diurungkan: asetmu tetap ada. Aset masih mati; ketik /aset untuk menyalakannya.",
    too_late="Sudah terlambat: asetmu sudah dihapus.",
    reminder=(
        "Besok, {date}, Yosan menghapus asetmu sesuai permintaanmu. "
        "Ketuk Urungkan untuk menyimpannya."
    ),
)

JA = DeletionLines(
    switch_off_button="資産をオフにする",
    keep_or_delete="資産をオフにします。資産の記録を残しますか、削除しますか？",
    keep_button="記録を残す",
    delete_button="記録を削除する",
    switched_off="資産をオフにしました。記録は残っています。/aset でまたオンにできます。",
    nothing_to_delete="資産をオフにしました。削除する記録はありませんでした。",
    explanation=(
        "続けると、{since}から記録した{count}件の資産とその履歴がすべて{date}に削除されます。"
        "記録、レシート、アカウントはそのまま残ります。\n\n"
        "{date}以降は元に戻せず、7日以内にバックアップからも消えます。\n\n"
        "コピーを残すには先にダウンロードしてください：/web と入力し、"
        "アカウントページの「データを書き出す」を使います。"
    ),
    continue_button="続ける",
    warning="本当によろしいですか？削除すると、資産の記録は二度と戻りません。",
    delete_anyway_button="削除する",
    type_word="確認のため、{word} と入力してください。",
    word="削除",
    wrong_word="{word} ではなかったので、何も削除していません。",
    will_delete="資産をオフにしました。{date}に記録が削除されます。気が変わったら、それまでに取消をタップしてください。",
    undo_button="↩️ 取消",
    undone="取り消しました。記録は残ります。資産はオフのままです。/aset でオンにできます。",
    too_late="取り消せません。資産の記録はすでに削除されました。",
    reminder="明日（{date}）、ご希望どおり資産の記録を削除します。残すには取消をタップしてください。",
)

DELETION_LINES: dict[str, DeletionLines] = {"en": EN, "id": ID, "ja": JA}


def is_deletion_word(text: str, lines: DeletionLines) -> bool:
    """Whether the whole message is the word step 3 asks for; case and full-width aside."""
    return normal_word(text) == normal_word(lines.word)


def deletion_lines_for(who: User | None) -> DeletionLines:
    return DELETION_LINES[language_of(who)]


def deletion_lines_in(language: str | None) -> DeletionLines:
    """For a message the person didn't start (the reminder): their kept language."""
    return DELETION_LINES.get(language or "en", EN)
