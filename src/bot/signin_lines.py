"""What the bot says about signing in to the web (2.2), in English, Indonesian and Japanese.

Kept apart from the other lines files so each stays small; one record per language, every
field filled, so a line missing from one fails the type check. The sign-in notice is sent
by the web back end (web/signin_notice.py) and "Not me" is answered by the bot
(bot/signin.py); both read these lines. A native Japanese reader should check the ja lines,
as with D41.
"""

from dataclasses import dataclass

from aiogram.types import User

from bot.language import language_of


@dataclass(frozen=True)
class SigninLines:
    notice: str  # {browser} {time}
    reset_notice: str  # {browser} {time}: forgot password was used on the web (D92)
    not_me: str  # the button that signs out everywhere
    reset_not_me: str  # under a password notice: signs out everywhere and removes it
    reset_undone: str  # the answer after that button
    email_notice: str  # {browser} {time}: an email was added or changed on the web (bug 138b)
    email_not_me: str  # under an email notice: removes it and its password, signs out
    email_undone: str  # the answer after that button, or WhatsApp's "bukan saya"
    whatsapp_notice: str  # a WhatsApp was connected or replaced, whoever did it (bug 138d)
    whatsapp_not_me: str  # under it: disconnects that WhatsApp and signs out everywhere
    whatsapp_undone: str  # the answer after that button
    whatsapp_already_gone: str  # that WhatsApp went since: the one connected now stays
    signed_out: str  # the notice after "Not me"
    browser_on_system: str  # {browser} {system}
    unknown_browser: str
    time_format: str  # strftime, in the person's own time zone


EN = SigninLines(
    notice=("New sign-in to Yosan on the web: {browser}, {time}. Not you? Tap the button below."),
    reset_notice=(
        "Your Yosan password was changed on the web: {browser}, {time}. "
        "Not you? Tap the button below."
    ),
    not_me="Not me: sign out everywhere",
    reset_not_me="Not me: sign out everywhere and remove the password",
    reset_undone=(
        "Done: every browser is signed out and the password is removed. "
        "Sign in with an email code to set a new one."
    ),
    email_notice=(
        "A new email was added to your Yosan account on the web: {browser}, {time}. "
        "Not you? Tap the button below."
    ),
    email_not_me="Not me: remove that email and sign out everywhere",
    email_undone=(
        "Done: that email and its password are removed, and every browser is signed out. "
        "Your chat with Yosan still works."
    ),
    whatsapp_notice=(
        "A WhatsApp was just connected to your Yosan account. Not you? Tap the button below: "
        "it disconnects that WhatsApp and signs out every browser."
    ),
    whatsapp_not_me="Not me: disconnect that WhatsApp",
    whatsapp_undone=(
        "Done: that WhatsApp is disconnected and every browser is signed out. "
        "Send /web here to sign in yourself."
    ),
    whatsapp_already_gone=(
        "That WhatsApp isn't connected any more, so the one connected now stays. "
        "Every browser is signed out."
    ),
    signed_out=(
        "Signed out everywhere: every browser has to sign in again. "
        "Send /web here to sign in yourself."
    ),
    browser_on_system="{browser} on {system}",
    unknown_browser="an unknown browser",
    time_format="%d/%m %H:%M",
)

ID = SigninLines(
    notice=(
        "Ada yang masuk ke Yosan di web: {browser}, {time}. Bukan kamu? Ketuk tombol di bawah."
    ),
    reset_notice=(
        "Kata sandi Yosan kamu diganti di web: {browser}, {time}. "
        "Bukan kamu? Ketuk tombol di bawah."
    ),
    not_me="Bukan saya: keluar di semua perangkat",
    reset_not_me="Bukan saya: keluar di semua perangkat dan hapus kata sandi",
    reset_undone=(
        "Selesai: semua browser sudah keluar dan kata sandinya dihapus. "
        "Masuk dengan kode email untuk membuat yang baru."
    ),
    email_notice=(
        "Email baru ditambahkan ke akun Yosan kamu di web: {browser}, {time}. "
        "Bukan kamu? Ketuk tombol di bawah."
    ),
    email_not_me="Bukan saya: hapus email itu dan keluar di semua perangkat",
    email_undone=(
        "Selesai: email itu dan kata sandinya sudah dihapus, dan semua browser sudah keluar. "
        "Chat-mu dengan Yosan tetap jalan."
    ),
    whatsapp_notice=(
        "Sebuah WhatsApp baru saja terhubung ke akun Yosan kamu. Bukan kamu? Ketuk tombol di "
        "bawah: WhatsApp itu diputus dan semua browser dikeluarkan."
    ),
    whatsapp_not_me="Bukan saya: putuskan WhatsApp itu",
    whatsapp_undone=(
        "Selesai: WhatsApp itu diputus dan semua browser dikeluarkan. "
        "Kirim /web di sini untuk masuk sendiri."
    ),
    whatsapp_already_gone=(
        "WhatsApp itu sudah tidak terhubung, jadi WhatsApp yang terhubung sekarang tetap. "
        "Semua browser sudah dikeluarkan."
    ),
    signed_out=(
        "Sudah keluar di semua perangkat: setiap browser harus masuk lagi. "
        "Kirim /web di sini untuk masuk sendiri."
    ),
    browser_on_system="{browser} di {system}",
    unknown_browser="browser yang tidak dikenal",
    time_format="%d/%m %H:%M",
)

JA = SigninLines(
    notice=(
        "Yosan のウェブに新しいログインがありました：{browser}、{time}。"
        "心当たりがなければ下のボタンを押してください。"
    ),
    reset_notice=(
        "Yosan のパスワードがウェブで変更されました：{browser}、{time}。"
        "心当たりがなければ下のボタンを押してください。"
    ),
    not_me="自分ではない：すべてログアウト",
    reset_not_me="自分ではない：すべてログアウトしてパスワードを削除",
    reset_undone=(
        "すべてのブラウザをログアウトし、パスワードを削除しました。"
        "メールのコードでサインインして、新しいパスワードを設定してください。"
    ),
    email_notice=(
        "Yosan のアカウントに、ウェブで新しいメールアドレスが追加されました：{browser}、{time}。"
        "心当たりがなければ下のボタンを押してください。"
    ),
    email_not_me="自分ではない：そのメールを削除してすべてログアウト",
    email_undone=(
        "そのメールアドレスとパスワードを削除し、すべてのブラウザをログアウトしました。"
        "Yosan とのチャットはそのまま使えます。"
    ),
    whatsapp_notice=(
        "YosanアカウントにWhatsAppが接続されました。心当たりがなければ下のボタンをタップしてください。"
        "そのWhatsAppの接続を解除し、すべてのブラウザからログアウトします。"
    ),
    whatsapp_not_me="自分ではない：そのWhatsAppを解除",
    whatsapp_undone=(
        "完了：そのWhatsAppの接続を解除し、すべてのブラウザからログアウトしました。"
        "自分でサインインするには、ここで /web を送ってください。"
    ),
    whatsapp_already_gone=(
        "そのWhatsAppはもう接続されていないため、今接続されているWhatsAppはそのままです。"
        "すべてのブラウザからログアウトしました。"
    ),
    signed_out=(
        "すべての端末からログアウトしました。どのブラウザも再ログインが必要です。"
        "ご自身でログインするには、ここで /web を送ってください。"
    ),
    browser_on_system="{system} の {browser}",
    unknown_browser="不明なブラウザ",
    time_format="%m/%d %H:%M",
)

SIGNIN_LINES = {"en": EN, "id": ID, "ja": JA}


def signin_lines_in(language: str | None) -> SigninLines:
    """English for a language Ava didn't keep or doesn't know."""
    return SIGNIN_LINES.get(language or "", EN)


def signin_lines_for(who: User | None) -> SigninLines:
    return SIGNIN_LINES[language_of(who)]
