"""The few lines only WhatsApp needs, in Indonesian, English and Japanese (D69).

Everything both chats say (a draft's card, "Saved", the limits, the daily summary) comes from
the bot's own lines (src/bot/lines_*.py), so Telegram and WhatsApp say the same things. These
cover what Telegram does with buttons or doesn't need: the typed words under a draft,
connecting by a code, and the sign-in link, whose code Telegram copies with a button and
whose message it won't let anyone forward. Signing up in the chat and the typed commands have
their own (sign_up_lines.py).
`{yes}`, `{edit}` and `{cancel}` are filled with the person's typed words (words.py).
"""

from dataclasses import dataclass
from typing import Final

from ava.whatsapp.connect import CODE_DIGITS
from bot.language import Language

# Where the web's Connect button is, in the web's own labels (web/src/i18n/*/whatsapp.ts), so a
# person can follow it. A wrong code and the newcomer guide both quote it, from here.
WEB_CONNECT_PATH: Final[dict[Language, str]] = {
    "id": "Akun → WhatsApp → Hubungkan",
    "en": "Account → WhatsApp → Connect",
    "ja": "アカウント → WhatsApp → つなぐ",
}


@dataclass(frozen=True)
class WhatsAppLines:
    draft_words: str  # under a draft's card: {yes} {edit} {cancel}
    pick_amount: str  # under "which amount?": the numbered amounts follow
    nothing_open: str
    # "ubah" or "ya" while a bare amount waits for its name (D112): {cancel}
    name_still_waiting: str
    connect_ask: str  # {account} {yes}
    connect_unknown: str
    connect_code_digits: str  # a code with a digit too many or too few (bug 132)
    # Under connect_unknown while web sign-up is on (D87): a web sign-up's code ran out.
    connect_unknown_web_sign_up: str
    connect_taken: str
    too_many_codes: str
    connected: str
    # A "YA" that would replace the WhatsApp of someone with no Telegram (bug 138): {connect}
    # is the connect word; {contact} is " (<operator contact>)", or nothing when none is set.
    move_held: str
    moved: str  # to the old chat, whose code finished the move
    # The web's one-time link (D118): {link} {web}. Its code comes as the next message.
    signin_link: str
    photo_not_attached: str  # {web}; as the bot's photo_not_kept (D68): never "send it again"
    # A bare amount's photo this service lost to a restart before the name came: the named
    # draft is dropped, not shown, so "ya" can't save it without its receipt (D112).
    photo_lost: str
    # A new draft took the place of an unsaved one (D116): {draft} is "kopi · Rp35.000".
    draft_replaced: str
    draft_replaced_with_photo: str  # the older one had a receipt photo: send that again
    not_on_whatsapp: str  # Telegram's /aset and /sheet: not on WhatsApp yet
    holding_not_on_whatsapp: str  # a typed holding: not drafted as spending (bug 134)
    not_read: str  # Ava refused the message with a 422 for a reason the service doesn't name
    # {not_me}: a WhatsApp-only person's password was changed on the web (D92). Not named
    # password_*, which the secrets lint reads as a hard-coded password.
    sign_in_changed: str
    email_changed: str  # an email added or changed on the web (bug 138b): {not_me}
    # A web sign-in, or several, since they last heard of one (D117): {time} {not_me}
    new_sign_in: str
    signed_out_everywhere: str  # "Not me" to that notice: {web}
    not_me_unasked: str  # no notice open; never "nothing happened" (bug 143), {web}


ID: Final = WhatsAppLines(
    draft_words=("Balas *{yes}* untuk simpan, *{edit}* untuk mengubah, *{cancel}* untuk batal."),
    pick_amount="Balas dengan nomornya:",
    nothing_open="Tidak ada draf yang menunggu. Tulis catatannya, misalnya kopi 35rb.",
    name_still_waiting=(
        "Belum ada draf: jumlahnya masih menunggu nama. Balas namanya, misalnya *kopi*,"
        " atau *{cancel}* untuk membuangnya."
    ),
    connect_ask="Hubungkan WhatsApp ini ke akun Yosan {account}? Balas *{yes}*.",
    connect_unknown=(
        "Kode itu salah atau sudah kedaluwarsa. Buat yang baru di web Yosan "
        f"({WEB_CONNECT_PATH['id']}) atau lewat /web di bot Telegram."
    ),
    connect_code_digits=(
        f"Kode untuk menghubungkan punya {CODE_DIGITS} angka. Periksa kodenya di web Yosan "
        f"({WEB_CONNECT_PATH['id']}), lalu kirim lagi."
    ),
    connect_unknown_web_sign_up="Mendaftar di situs web? Ambil kode baru di halaman Hubungkan.",
    connect_taken="WhatsApp ini sudah terhubung ke akun Yosan lain.",
    too_many_codes="Terlalu banyak kode yang salah. Coba lagi dalam satu jam.",
    connected="Terhubung ✅ Catat dari sini, misalnya kopi 35rb.",
    move_held=(
        "Hampir selesai. Akun ini sudah terhubung ke WhatsApp lain, jadi WhatsApp itu harus "
        "setuju dulu: kirim pesan yang sama (*{connect}* dan kodenya) dari WhatsApp yang "
        "terhubung sekarang, sebelum kodenya habis. Setelah itu Yosan menjawab di sini.\n"
        "Nomor lama sudah tidak ada? Minta bantuan pengelola Yosan{contact}."
    ),
    moved=(
        "Selesai: akunmu pindah ke WhatsApp yang lebih dulu mengirim kode ini. Chat ini tidak "
        "terhubung lagi ke akunmu."
    ),
    signin_link=(
        "Ini tautan masuk ke Yosan di web. Buka tautannya, lalu isi kode di pesan berikutnya. "
        "Keduanya berlaku sekali, selama 5 menit. Jangan bagikan ke siapa pun: dengan keduanya, "
        "orang lain bisa masuk ke akunmu. Untuk perangkat lain, kirim *{web}* lagi.\n{link}"
    ),
    photo_not_attached=(
        "Catatannya tersimpan, tapi fotonya tidak. "
        "Kamu bisa menambahkannya ke catatan ini di web (kirim {web})."
    ),
    photo_lost="Fotonya hilang karena Yosan baru dimulai ulang, kirim lagi ya",
    draft_replaced="Draf sebelumnya ({draft}) belum disimpan. Kirim lagi kalau mau dicatat.",
    draft_replaced_with_photo=(
        "Draf sebelumnya ({draft}) belum disimpan. Kirim lagi fotonya dengan keterangannya "
        "kalau mau dicatat."
    ),
    not_on_whatsapp="Itu belum ada di WhatsApp. Untuk sekarang, pakai aplikasi web atau Telegram.",
    holding_not_on_whatsapp=(
        "Sepertinya itu aset, bukan pengeluaran, jadi tidak dicatat. Aset belum bisa dicatat "
        "di WhatsApp. Untuk sekarang, catat aset di aplikasi web atau Telegram."
    ),
    not_read=(
        "Pesan itu tidak bisa dibaca, jadi tidak disimpan. Coba tulis ulang, misalnya *kopi 35rb*."
    ),
    sign_in_changed="Kata sandi Yosan Anda diganti di web. Bukan Anda? Balas *{not_me}*.",
    email_changed=(
        "Email baru ditambahkan ke akun Yosan kamu di web. Bukan kamu? Balas *{not_me}* untuk "
        "menghapus email itu dan kata sandinya, dan mengeluarkan semua browser."
    ),
    new_sign_in=(
        "Ada yang masuk ke Yosan kamu di web sejak {time}. "
        "Bukan kamu? Balas *{not_me}* untuk mengeluarkan semua browser."
    ),
    signed_out_everywhere=(
        "Selesai: semua browser sudah keluar dari Yosan. Untuk masuk lagi, kirim *{web}*."
    ),
    not_me_unasked=(
        "Tidak ada pemberitahuan yang masih menunggu jawaban. Kalau ada yang masuk tanpa "
        'izinmu, kirim *{web}*, lalu pilih "Keluar di semua perangkat" di halaman Akun. Ada '
        'email yang tidak kamu kenal? Pilih "Hapus" di sebelahnya dulu.'
    ),
)

EN: Final = WhatsAppLines(
    draft_words="Reply *{yes}* to save, *{edit}* to change it, *{cancel}* to drop it.",
    pick_amount="Reply with its number:",
    nothing_open="No draft is waiting. Write the entry, for example kopi 35rb.",
    name_still_waiting=(
        "No draft yet: the amount is still waiting for its name. Reply with the name, for"
        " example *kopi*, or *{cancel}* to drop it."
    ),
    connect_ask="Connect this WhatsApp to the Yosan account {account}? Reply *{yes}*.",
    connect_unknown=(
        "That code is wrong or expired. Make a new one on Yosan's web app "
        f"({WEB_CONNECT_PATH['en']}) or under /web in the Telegram bot."
    ),
    connect_code_digits=(
        f"A connect code has {CODE_DIGITS} digits. Check the code on Yosan's web app "
        f"({WEB_CONNECT_PATH['en']}) and send it again."
    ),
    connect_unknown_web_sign_up="Signing up on the website? Get a new code on the Connect page.",
    connect_taken="This WhatsApp is already connected to another Yosan account.",
    too_many_codes="Too many wrong codes. Try again in an hour.",
    connected="Connected ✅ Record from here, for example kopi 35rb.",
    move_held=(
        "Almost done. This account already has another WhatsApp, so that WhatsApp has to agree "
        "first: send the same message (*{connect}* and the code) from the WhatsApp connected "
        "now, before the code runs out. Then Yosan answers here.\n"
        "Lost the old number? Ask Yosan's operator for help{contact}."
    ),
    moved=(
        "Done: your account moved to the WhatsApp that sent this code first. This chat no "
        "longer reaches your account."
    ),
    signin_link=(
        "Here's your sign-in link for Yosan on the web. Open it, then type the code in the next "
        "message. Both work once, for 5 minutes. Don't share them: with both, someone else can "
        "sign in as you. For another device, send *{web}* again.\n{link}"
    ),
    photo_not_attached=(
        "The entry is saved, but its photo wasn't kept. "
        "You can add it to this entry on the web (send {web})."
    ),
    photo_lost="The photo was lost because Yosan just restarted. Please send it again.",
    draft_replaced=(
        "The draft before this one ({draft}) wasn't saved. Send it again to record it."
    ),
    draft_replaced_with_photo=(
        "The draft before this one ({draft}) wasn't saved. Send its photo again, with the "
        "caption, to record it."
    ),
    not_on_whatsapp="That isn't on WhatsApp yet. For now, use the web app or Telegram.",
    holding_not_on_whatsapp=(
        "That looks like an asset, not spending, so it wasn't recorded. Assets can't be "
        "recorded on WhatsApp yet. For now, record them in the web app or on Telegram."
    ),
    not_read=(
        "I couldn't read that message, so nothing was saved. "
        "Try writing it again, like *coffee 35k*."
    ),
    sign_in_changed="Your Yosan password was changed on the web. Not you? Reply *{not_me}*.",
    email_changed=(
        "A new email was added to your Yosan account on the web. Not you? Reply *{not_me}* to "
        "remove that email and its password, and sign every browser out."
    ),
    new_sign_in=(
        "Your Yosan has been signed in to on the web since {time}. "
        "Not you? Reply *{not_me}* to sign every browser out."
    ),
    signed_out_everywhere=(
        "Done: every browser is signed out of Yosan. To sign in again, send *{web}*."
    ),
    not_me_unasked=(
        "No notice is waiting for an answer. If someone got in without your say-so, send "
        '*{web}*, then choose "Sign out on every device" on the Account page. An email '
        'there you don\'t know? Choose "Remove" beside it first.'
    ),
)

JA: Final = WhatsAppLines(
    draft_words="保存は *{yes}*、変更は *{edit}*、取り消しは *{cancel}* と返信してください。",
    pick_amount="番号で返信してください：",
    nothing_open="待っている下書きはありません。「kopi 35rb」のように書いてください。",
    name_still_waiting=(
        "まだ下書きはありません。金額が名前を待っています。「*kopi*」のように名前を返信するか、"
        "*{cancel}* で取り消してください。"
    ),
    connect_ask=(
        "このWhatsAppをYosanのアカウント {account} につなぎますか？ *{yes}* と返信してください。"
    ),
    connect_unknown=(
        f"そのコードは違うか、期限切れです。YosanのWeb（{WEB_CONNECT_PATH['ja']}）か、"
        "Telegramのボットの /web で新しいコードを作ってください。"
    ),
    connect_code_digits=(
        f"つなぐためのコードは{CODE_DIGITS}桁です。YosanのWeb（{WEB_CONNECT_PATH['ja']}）で"
        "コードを確かめて、もう一度送ってください。"
    ),
    connect_unknown_web_sign_up="ウェブサイトで登録中ですか？「つなぐ」ページで新しいコードを取得してください。",
    connect_taken="このWhatsAppは、すでに別のYosanアカウントにつながっています。",
    too_many_codes="間違ったコードが多すぎます。1時間後にもう一度どうぞ。",
    connected="つながりました ✅ ここから記録できます。例：kopi 35rb",
    move_held=(
        "あと少しです。このアカウントには別のWhatsAppがつながっているため、先にそのWhatsAppの"
        "同意が必要です。今つながっているWhatsAppから、同じメッセージ（*{connect}* とコード）を"
        "コードの期限内に送ってください。そのあと、Yosanはこちらで返信します。\n"
        "前の番号がもう使えない場合は、Yosanの運営者に相談してください{contact}。"
    ),
    moved=(
        "完了しました。アカウントは、このコードを先に送ったWhatsAppに移りました。"
        "このチャットはもうアカウントにつながっていません。"
    ),
    signin_link=(
        "Yosan ウェブ版のサインインリンクです。リンクを開いて、次のメッセージのコードを入力して"
        "ください。どちらも1回だけ、5分間有効です。両方を知っている人はあなたとしてサインイン"
        "できるので、誰にも教えないでください。別の端末では、もう一度 *{web}* と送ってください。"
        "\n{link}"
    ),
    photo_not_attached=(
        "記録は保存しましたが、写真は保存できませんでした。"
        "ウェブ（{web} と送信）でこの記録に追加できます。"
    ),
    photo_lost="Yosanが再起動したため、写真が消えてしまいました。もう一度送ってください。",
    draft_replaced="前の下書き（{draft}）は保存されていません。記録するには、もう一度送ってください。",
    draft_replaced_with_photo=(
        "前の下書き（{draft}）は保存されていません。記録するには、写真を説明つきで"
        "もう一度送ってください。"
    ),
    not_on_whatsapp=(
        "それはまだ WhatsApp にはありません。今は Web アプリか Telegram をお使いください。"
    ),
    holding_not_on_whatsapp=(
        "支出ではなく資産のようなので、記録していません。資産はまだ WhatsApp では記録できません。"
        "今は Web アプリか Telegram で記録してください。"
    ),
    not_read=(
        "そのメッセージは読み取れなかったので、保存していません。"
        "「コーヒー 500円」のように書き直してください。"
    ),
    sign_in_changed=(
        "Yosan のパスワードがウェブで変更されました。心当たりがなければ *{not_me}* と"
        "返信してください。"
    ),
    email_changed=(
        "Yosan のアカウントに、ウェブで新しいメールアドレスが追加されました。心当たりがなければ "
        "*{not_me}* と返信してください。そのメールアドレスとパスワードを削除し、すべてのブラウザを"
        "ログアウトします。"
    ),
    new_sign_in=(
        "{time} 以降に、Yosan のウェブへのログインがありました。心当たりがなければ *{not_me}* と"
        "返信してください。すべてのブラウザをログアウトします。"
    ),
    signed_out_everywhere=(
        "すべてのブラウザをログアウトしました。もう一度ログインするには *{web}* と送ってください。"
    ),
    not_me_unasked=(
        "返事を待っているお知らせはありません。知らないうちに誰かがログインしていたら、"
        "*{web}* と送り、アカウントページで「すべての端末でサインアウト」を選んでください。"
        "知らないメールがあれば、先にその横の「削除」を選んでください。"
    ),
)

LINES: Final[dict[Language, WhatsAppLines]] = {"id": ID, "en": EN, "ja": JA}
