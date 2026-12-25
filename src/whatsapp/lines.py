"""The few lines only WhatsApp needs, in Indonesian, English and Japanese (D69).

Everything both chats say (a draft's card, "Saved", the limits, the sign-in link, the daily
summary) comes from the bot's own lines (src/bot/lines_*.py), so Telegram and WhatsApp say
the same things. These cover what Telegram does with buttons or doesn't need: the typed
words under a draft and connecting by a code. Signing up in the chat and the typed
commands have their own (sign_up_lines.py).
`{yes}`, `{edit}` and `{cancel}` are filled with the person's typed words (words.py).
"""

from dataclasses import dataclass
from typing import Final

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
    connect_ask: str  # {account} {yes}
    connect_unknown: str
    # Under connect_unknown while web sign-up is on (D87): a web sign-up's code ran out.
    connect_unknown_web_sign_up: str
    connect_taken: str
    too_many_codes: str
    connected: str
    web_needs_telegram: str
    photo_not_attached: str  # {web}; as the bot's photo_not_kept (D68): never "send it again"
    photo_not_attached_no_web: str  # the same, for someone "web" can't give a link to yet
    summary_footer: str  # replaces the bot's, which names /summary
    help: str  # {yes} {edit} {cancel}
    help_web: str  # {web}; added below help only for someone "web" can give a link to
    # For someone with no Telegram but a sign-in email (D87, D92): the web's email sign-in.
    help_web_email: str  # {web}
    web_by_email: str  # {url}
    # {not_me}: a WhatsApp-only person's password was changed on the web (D92). Not named
    # password_*, which the secrets lint reads as a hard-coded password.
    sign_in_changed: str
    not_me_unasked: str  # "Not me" typed when no password notice is open


ID: Final = WhatsAppLines(
    draft_words=("Balas *{yes}* untuk simpan, *{edit}* untuk mengubah, *{cancel}* untuk batal."),
    pick_amount="Balas dengan nomornya:",
    nothing_open="Tidak ada draf yang menunggu. Tulis catatannya, misalnya kopi 35rb.",
    connect_ask="Hubungkan WhatsApp ini ke akun Yosan {account}? Balas *{yes}*.",
    connect_unknown=(
        "Kode itu salah atau sudah kedaluwarsa. Buat yang baru di web Yosan "
        f"({WEB_CONNECT_PATH['id']}) atau lewat /web di bot Telegram."
    ),
    connect_unknown_web_sign_up="Mendaftar di situs web? Ambil kode baru di halaman Hubungkan.",
    connect_taken="WhatsApp ini sudah terhubung ke akun Yosan lain.",
    too_many_codes="Terlalu banyak kode yang salah. Coba lagi dalam satu jam.",
    connected="Terhubung ✅ Catat dari sini, misalnya kopi 35rb.",
    web_needs_telegram=(
        "Untuk saat ini tautan masuk dikirim lewat Telegram: kirim /web ke bot Yosan."
    ),
    photo_not_attached=(
        "Catatannya tersimpan, tapi fotonya tidak. "
        "Kamu bisa menambahkannya ke catatan ini di web (kirim {web})."
    ),
    photo_not_attached_no_web="Catatannya tersimpan, tapi fotonya tidak.",
    summary_footer="Ubah atau matikan ringkasan ini di halaman Akun.",
    help=(
        "Tulis pengeluaranmu seperti cerita ke teman (kopi 35rb), kirim foto struk dengan "
        "keterangan, atau tanya soal uangmu.\n"
        "Di bawah draf: *{yes}* simpan, *{edit}* ubah, *{cancel}* batal."
    ),
    help_web="*{web}*: tautan masuk ke aplikasi web.",
    help_web_email="*{web}*: cara masuk ke aplikasi web dengan email Anda.",
    web_by_email="Buka {url} dan masuk dengan email Anda: Yosan mengirim kodenya ke email itu.",
    sign_in_changed="Kata sandi Yosan Anda diganti di web. Bukan Anda? Balas *{not_me}*.",
    not_me_unasked="Tidak ada perubahan kata sandi yang perlu dijawab.",
)

EN: Final = WhatsAppLines(
    draft_words="Reply *{yes}* to save, *{edit}* to change it, *{cancel}* to drop it.",
    pick_amount="Reply with its number:",
    nothing_open="No draft is waiting. Write the entry, for example kopi 35rb.",
    connect_ask="Connect this WhatsApp to the Yosan account {account}? Reply *{yes}*.",
    connect_unknown=(
        "That code is wrong or expired. Make a new one on Yosan's web app "
        f"({WEB_CONNECT_PATH['en']}) or under /web in the Telegram bot."
    ),
    connect_unknown_web_sign_up="Signing up on the website? Get a new code on the Connect page.",
    connect_taken="This WhatsApp is already connected to another Yosan account.",
    too_many_codes="Too many wrong codes. Try again in an hour.",
    connected="Connected ✅ Record from here, for example kopi 35rb.",
    web_needs_telegram="Sign-in links come through Telegram for now: send /web to the Yosan bot.",
    photo_not_attached=(
        "The entry is saved, but its photo wasn't kept. "
        "You can add it to this entry on the web (send {web})."
    ),
    photo_not_attached_no_web="The entry is saved, but its photo wasn't kept.",
    summary_footer="Change or turn off this summary on the Account page.",
    help=(
        "Write what you spent as you'd tell a friend (kopi 35rb), send a receipt photo with "
        "a caption, or ask about your money.\n"
        "Under a draft: *{yes}* saves, *{edit}* changes it, *{cancel}* drops it."
    ),
    help_web="*{web}*: a sign-in link for the web app.",
    help_web_email="*{web}*: how to sign in to the web app with your email.",
    web_by_email="Open {url} and sign in with your email: Yosan sends the code there.",
    sign_in_changed="Your Yosan password was changed on the web. Not you? Reply *{not_me}*.",
    not_me_unasked="There's no password change to answer.",
)

JA: Final = WhatsAppLines(
    draft_words="保存は *{yes}*、変更は *{edit}*、取り消しは *{cancel}* と返信してください。",
    pick_amount="番号で返信してください：",
    nothing_open="待っている下書きはありません。「kopi 35rb」のように書いてください。",
    connect_ask=(
        "このWhatsAppをYosanのアカウント {account} につなぎますか？ *{yes}* と返信してください。"
    ),
    connect_unknown=(
        f"そのコードは違うか、期限切れです。YosanのWeb（{WEB_CONNECT_PATH['ja']}）か、"
        "Telegramのボットの /web で新しいコードを作ってください。"
    ),
    connect_unknown_web_sign_up="ウェブサイトで登録中ですか？「つなぐ」ページで新しいコードを取得してください。",
    connect_taken="このWhatsAppは、すでに別のYosanアカウントにつながっています。",
    too_many_codes="間違ったコードが多すぎます。1時間後にもう一度どうぞ。",
    connected="つながりました ✅ ここから記録できます。例：kopi 35rb",
    web_needs_telegram=(
        "サインインのリンクは今のところTelegramで届きます。Yosanボットに /web を送ってください。"
    ),
    photo_not_attached=(
        "記録は保存しましたが、写真は保存できませんでした。"
        "ウェブ（{web} と送信）でこの記録に追加できます。"
    ),
    photo_not_attached_no_web="記録は保存しましたが、写真は保存できませんでした。",
    summary_footer="このまとめはアカウントのページで変更や停止ができます。",
    help=(
        "使ったお金を友だちに話すように書くか（kopi 35rb）、説明つきでレシートの写真を送るか、"
        "お金について質問してください。\n"
        "下書きには *{yes}* で保存、*{edit}* で変更、*{cancel}* で取り消し。"
    ),
    help_web="*{web}*：Webアプリのサインインリンク。",
    help_web_email="*{web}*：メールでWebアプリにサインインする方法。",
    web_by_email=(
        "{url} を開いて、メールアドレスでサインインしてください。コードはそのメールに届きます。"
    ),
    sign_in_changed=(
        "Yosan のパスワードがウェブで変更されました。心当たりがなければ *{not_me}* と"
        "返信してください。"
    ),
    not_me_unasked="答えるべきパスワードの変更はありません。",
)

LINES: Final[dict[Language, WhatsAppLines]] = {"id": ID, "en": EN, "ja": JA}
