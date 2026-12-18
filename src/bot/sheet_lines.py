"""What the bot says about the Google Sheet (A6a, D62), in English, Indonesian and Japanese.

Kept apart from the other lines files so each stays small; one record per language, every
field filled, so a line missing from one fails the type check. `{slots}` are filled in by
bot/sheet_cards.py. The refusals are keyed by Yosan's problem names (src/ava/sheet/connect.py,
`ConnectProblem`), and the sheet languages' own names are one shared table, since each
language is named in itself whatever the bot's language.
"""

from dataclasses import dataclass
from typing import Final

from aiogram.types import User

from bot.language import language_of

SHEET_LANGUAGE_NAMES: Final = {"id": "Indonesia", "en": "English", "ja": "日本語"}
NEW_SHEET_URL: Final = "https://sheets.new"


@dataclass(frozen=True)
class SheetLines:
    unavailable: str
    assets_first: str
    switch_on: str
    not_now: str
    not_now_reply: str
    retry_button: str
    connected: str
    open_button: str
    sheet_at: str  # the link follows
    read_only: str
    web_page: str  # the web's Google Sheet page follows
    updated: str  # {when}
    not_written_yet: str
    refresh_button: str
    refreshing: str
    refreshed_recently: str
    language_button: str
    pick_language: str
    language_set: str  # {language}
    entries_on_button: str
    entries_off_button: str
    entries_yes: str
    entries_not_now_reply: str
    entries_on: str
    entries_off: str
    entries_unchanged: str
    replace_button: str
    replace_question: str
    replace_yes: str
    disconnect_button: str
    disconnect_question: str
    disconnect_yes: str
    cancel: str
    cancelled: str
    disconnected: str
    lost_not_found: str
    lost_forbidden: str
    paused: str
    still_paused: str
    google_down: str
    back: str
    gone: str


EN = SheetLines(
    unavailable="The Google Sheet isn't available yet.",
    assets_first="The Google Sheet shows your assets, so switch assets on first: /aset",
    switch_on="Connect a sheet",
    not_now="Not now",
    not_now_reply="Alright. Type /sheet whenever you want it.",
    retry_button="🔁 Try again",
    connected="✅ Sheet connected. Yosan fills it in a moment and keeps it up to date.",
    open_button="Open sheet",
    sheet_at="Your Google Sheet:",
    read_only=(
        "The sheet is read-only: Yosan doesn't read changes made there, and writes over them "
        "at the next update. Change your entries and assets in Yosan, and the sheet follows."
    ),
    web_page="Everything about your sheet, on the web:",
    updated="Updated {when}",
    not_written_yet="Being filled in: it shows your assets in a moment.",
    refresh_button="🔄 Update now",
    refreshing="Updating your sheet now.",
    refreshed_recently="It was updated less than a minute ago. Try again in a minute.",
    language_button="🌐 Sheet language",
    pick_language="Which language should the sheet use?",
    language_set="The sheet is now in {language}. It changes at the next update.",
    entries_on_button="📒 Switch the Entries tab on",
    entries_off_button="📒 Switch the Entries tab off",
    entries_yes="Switch on",
    entries_not_now_reply="Alright. The Entries tab stays off.",
    entries_on="The Entries tab is on. It shows up in the sheet within a few minutes.",
    entries_off="The Entries tab is off. What's written stays in the sheet.",
    entries_unchanged="The Entries tab didn't change. Try again in a moment.",
    replace_button="Replace sheet",
    replace_question=(
        "Replace the sheet? The current one keeps updating until a new empty sheet passes "
        "every check. Then Yosan stops writing to the old one, adds a line saying so, and "
        "leaves the rest as it is."
    ),
    replace_yes="Replace",
    disconnect_button="Disconnect",
    disconnect_question=(
        "Disconnect the sheet? Yosan stops updating it and writes one last line saying so. "
        "The sheet stays in your Drive."
    ),
    disconnect_yes="Disconnect",
    cancel="Cancel",
    cancelled="Nothing changed.",
    disconnected=(
        "The sheet is disconnected. It stays in your Drive. Remove Yosan from Share to end "
        "its access too."
    ),
    lost_not_found=(
        "Yosan can't open your sheet any more. It may have been deleted or unshared. Share it "
        "again as Editor and tap 🔁 Try again, or connect a new one."
    ),
    lost_forbidden=(
        "Yosan can't write to your sheet any more: it's shared as Viewer. Change it back to "
        "Editor and tap 🔁 Try again, or connect a new one."
    ),
    paused="Yosan couldn't update your sheet. We've been told; you can tap 🔁 Try again.",
    still_paused="Still not working. We've been told and are looking into it.",
    google_down="Google isn't answering; Yosan keeps trying.",
    back="✅ Your sheet is back. Yosan updates it again.",
    gone="That sheet is no longer connected. Type /sheet to see where things are.",
)

ID = SheetLines(
    unavailable="Google Sheet belum tersedia.",
    assets_first="Google Sheet menampilkan aset kamu, jadi nyalakan Aset dulu: /aset",
    switch_on="Sambungkan sheet",
    not_now="Nanti saja",
    not_now_reply="Baik. Ketik /sheet kapan pun kamu mau.",
    retry_button="🔁 Coba lagi",
    connected="✅ Sheet tersambung. Yosan mengisinya sebentar lagi dan terus memperbaruinya.",
    open_button="Buka sheet",
    sheet_at="Google Sheet kamu:",
    read_only=(
        "Sheet ini hanya untuk dilihat: Yosan tidak membaca perubahan di sheet dan akan "
        "menimpanya di pembaruan berikutnya. Ubah catatan dan aset di Yosan, nanti sheet ikut "
        "berubah."
    ),
    web_page="Atur sheet kamu di web:",
    updated="Diperbarui {when}",
    not_written_yet="Sedang diisi: aset kamu muncul sebentar lagi.",
    refresh_button="🔄 Perbarui sekarang",
    refreshing="Sheet kamu diperbarui sekarang.",
    refreshed_recently="Baru diperbarui kurang dari semenit lalu. Coba lagi sebentar lagi.",
    language_button="🌐 Bahasa sheet",
    pick_language="Sheet pakai bahasa apa?",
    language_set="Sheet sekarang dalam {language}. Berubah di pembaruan berikutnya.",
    entries_on_button="📒 Nyalakan tab Catatan",
    entries_off_button="📒 Matikan tab Catatan",
    entries_yes="Nyalakan",
    entries_not_now_reply="Baik. Tab Catatan tetap mati.",
    entries_on="Tab Catatan dinyalakan. Muncul di sheet dalam beberapa menit.",
    entries_off="Tab Catatan dimatikan. Isinya tetap di sheet.",
    entries_unchanged="Tab Catatan tidak berubah. Coba lagi sebentar lagi.",
    replace_button="Ganti sheet",
    replace_question=(
        "Ganti sheet? Sheet yang sekarang tetap diperbarui sampai sheet baru yang kosong "
        "lolos semua pemeriksaan. Setelah itu Yosan berhenti menulis ke sheet lama, "
        "menambahkan baris bahwa sheet tidak diperbarui lagi, dan membiarkan sisanya."
    ),
    replace_yes="Ganti",
    disconnect_button="Putuskan",
    disconnect_question=(
        "Putuskan sheet? Yosan berhenti memperbaruinya dan menulis satu baris terakhir bahwa "
        "sheet tidak diperbarui lagi. Sheet tetap di Drive kamu."
    ),
    disconnect_yes="Putuskan",
    cancel="Batal",
    cancelled="Tidak ada yang berubah.",
    disconnected=(
        "Sheet diputus. Sheet tetap di Drive kamu. Hapus Yosan dari Bagikan untuk mengakhiri "
        "aksesnya juga."
    ),
    lost_not_found=(
        "Yosan tidak bisa membuka sheet kamu lagi. Mungkin sudah dihapus atau tidak dibagikan "
        "lagi. Bagikan lagi sebagai Editor lalu ketuk 🔁 Coba lagi, atau sambungkan sheet baru."
    ),
    lost_forbidden=(
        "Yosan tidak bisa menulis ke sheet kamu lagi: sheet dibagikan sebagai Viewer. Ubah "
        "lagi ke Editor lalu ketuk 🔁 Coba lagi, atau sambungkan sheet baru."
    ),
    paused=(
        "Yosan tidak bisa memperbarui sheet kamu. Kami sudah diberi tahu; "
        "kamu bisa tekan 🔁 Coba lagi."
    ),
    still_paused="Masih belum bisa. Kami sudah diberi tahu dan sedang memeriksanya.",
    google_down="Google tidak menjawab; Yosan terus mencoba.",
    back="✅ Sheet kamu kembali. Yosan memperbaruinya lagi.",
    gone="Sheet itu sudah tidak tersambung. Ketik /sheet untuk melihat keadaannya.",
)

JA = SheetLines(
    unavailable="Googleスプレッドシートはまだ使えません。",
    assets_first=(
        "Googleスプレッドシートには資産が表示されるので、先に資産をオンにしてください: /aset"
    ),
    switch_on="シートをつなぐ",
    not_now="あとで",
    not_now_reply="わかりました。必要なときに /sheet と入力してください。",
    retry_button="🔁 もう一度",
    connected="✅ シートをつなぎました。まもなく記入し、その後も最新に保ちます。",
    open_button="シートを開く",
    sheet_at="あなたのGoogleスプレッドシート:",
    read_only=(
        "シートは閲覧専用です。シートでの変更はYosanには届かず、次の更新で上書きされます。"
        "記録や資産はYosanで変更すると、シートにも反映されます。"
    ),
    web_page="ウェブでシートを管理:",
    updated="{when}に更新",
    not_written_yet="記入中です。まもなく資産が表示されます。",
    refresh_button="🔄 今すぐ更新",
    refreshing="シートを今すぐ更新します。",
    refreshed_recently="1分以内に更新したばかりです。少ししてからもう一度試してください。",
    language_button="🌐 シートの言語",
    pick_language="シートの言語を選んでください。",
    language_set="シートの言語を{language}にしました。次の更新で変わります。",
    entries_on_button="📒 記録タブをオンにする",
    entries_off_button="📒 記録タブをオフにする",
    entries_yes="オンにする",
    entries_not_now_reply="わかりました。記録タブはオフのままです。",
    entries_on="記録タブをオンにしました。数分でシートに表示されます。",
    entries_off="記録タブをオフにしました。書き込まれた内容はシートに残ります。",
    entries_unchanged="記録タブは変わっていません。少ししてからもう一度試してください。",
    replace_button="シートを替える",
    replace_question=(
        "シートを替えますか? 新しい空のシートがすべての確認に通るまで、"
        "今のシートは更新され続けます。"
        "その後Yosanは古いシートへの書き込みをやめ、その旨を1行書き、ほかはそのままにします。"
    ),
    replace_yes="替える",
    disconnect_button="切断",
    disconnect_question=(
        "シートを切断しますか? Yosanは更新をやめ、更新を停止した旨を最後に1行書きます。"
        "シートはあなたのドライブに残ります。"
    ),
    disconnect_yes="切断",
    cancel="キャンセル",
    cancelled="何も変わっていません。",
    disconnected=(
        "シートを切断しました。シートはドライブに残ります。Yosanのアクセスも終えるには、"
        "共有からYosanを外してください。"
    ),
    lost_not_found=(
        "Yosanはあなたのシートを開けなくなりました。削除されたか、共有が外された可能性があります。"
        "編集者としてもう一度共有して 🔁 もう一度 をタップするか、新しいシートをつないでください。"
    ),
    lost_forbidden=(
        "Yosanはあなたのシートに書き込めなくなりました。閲覧者として共有されています。"
        "編集者に戻して 🔁 もう一度 をタップするか、新しいシートをつないでください。"
    ),
    paused=(
        "Yosanはあなたのシートを更新できませんでした。担当者に連絡済みです。"
        "🔁 もう一度 で試せます。"
    ),
    still_paused="まだうまくいきません。担当者に連絡済みで、確認しています。",
    google_down="Googleが応答していません。Yosanは試し続けています。",
    back="✅ シートが戻りました。Yosanがまた更新します。",
    gone="そのシートはもうつながっていません。/sheet で状況を確認できます。",
)

SHEET_LINES: Final = {"en": EN, "id": ID, "ja": JA}


def sheet_lines_for(who: User | None) -> SheetLines:
    return SHEET_LINES[language_of(who)]


def sheet_lines_in(language: str | None) -> SheetLines:
    """For a message the person didn't start (a lost sheet): their kept language."""
    return SHEET_LINES.get(language or "en", EN)
