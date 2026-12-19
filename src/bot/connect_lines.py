"""What the bot says when someone connects their Telegram to an email account (D73), in
English, Indonesian and Japanese.

One record per language, every field filled, so a line missing from one fails the type
check. A native Japanese reader should check the ja lines, as with D41.
"""

from dataclasses import dataclass

from aiogram.types import User

from bot.language import language_of


@dataclass(frozen=True)
class ConnectLines:
    question: str  # {email}: masked, r***@gmail.com
    connect: str
    cancel: str
    connected: str
    declined: str
    gone: str
    has_account: str


EN = ConnectLines(
    question=(
        "Connect this Telegram to the Yosan account {email}? Only say yes if that's your "
        "email and you just tapped Connect Telegram on the Yosan page."
    ),
    connect="✅ Connect",
    cancel="❌ Not me",
    connected=(
        "Connected. Your Yosan account is ready: send an entry like 'kopi 35rb', or go back "
        "to the page."
    ),
    declined="Not connected. Nothing was linked to this Telegram.",
    gone="This connect link is used or expired. Tap Connect Telegram on the Yosan page again.",
    has_account=(
        "This Telegram already has its own Yosan account. Sign in on the page with Telegram, "
        "then add your email under Akun."
    ),
)

ID = ConnectLines(
    question=(
        "Hubungkan Telegram ini ke akun Yosan {email}? Jawab ya hanya jika itu emailmu dan "
        "kamu baru saja mengetuk Hubungkan Telegram di halaman Yosan."
    ),
    connect="✅ Hubungkan",
    cancel="❌ Bukan saya",
    connected=(
        "Tersambung. Akun Yosan-mu siap: kirim catatan seperti 'kopi 35rb', atau kembali ke "
        "halamannya."
    ),
    declined="Tidak disambungkan. Tidak ada yang ditautkan ke Telegram ini.",
    gone=(
        "Tautan ini sudah dipakai atau kedaluwarsa. Ketuk Hubungkan Telegram di halaman Yosan lagi."
    ),
    has_account=(
        "Telegram ini sudah punya akun Yosan sendiri. Masuk di halamannya dengan Telegram, lalu "
        "tambahkan emailmu di Akun."
    ),
)

JA = ConnectLines(
    question=(
        "この Telegram を Yosan アカウント {email} につなぎますか？ ご自分のメールで、Yosan の"
        "ページで「Telegram をつなぐ」を押したばかりの場合だけ「つなぐ」を選んでください。"
    ),
    connect="✅ つなぐ",
    cancel="❌ 私ではない",
    connected=(
        "つながりました。Yosan アカウントの準備ができました。「kopi 35rb」のように記録を"
        "送るか、ページに戻ってください。"
    ),
    declined="つなぎませんでした。この Telegram には何もリンクされていません。",
    gone=(
        "このリンクは使用済みか期限切れです。Yosan のページでもう一度「Telegram をつなぐ」を"
        "押してください。"
    ),
    has_account=(
        "この Telegram にはすでに Yosan アカウントがあります。ページで Telegram でサインイン"
        "してから、「アカウント」でメールを追加してください。"
    ),
)

CONNECT_LINES = {"en": EN, "id": ID, "ja": JA}


def connect_lines_for(who: User | None) -> ConnectLines:
    return CONNECT_LINES[language_of(who)]
