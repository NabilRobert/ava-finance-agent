"""What a stranger hears around the agreement on WhatsApp: what Yosan is, the two ways in,
and a short reminder for the next messages (newcomer_guide.py). The agreement's own summary
stays in sign_up_lines.py, so its wording and versioning don't move. One record per
language, every field filled.

Placeholders: the typed words {agree} and {connect}, filled in the person's language
(words.py). The web's labels come from lines.py's WEB_CONNECT_PATH, shared with a wrong
code's reply, and the Telegram button's (Hubungkan WhatsApp) is quoted as the bot shows
it, so a person can find them.
"""

from dataclasses import dataclass
from typing import Final

from bot.language import Language
from whatsapp.lines import WEB_CONNECT_PATH


@dataclass(frozen=True)
class NewcomerLines:
    """A stranger's guide and reminder, in one language."""

    intro: str  # what Yosan is, in one line
    not_saved: str  # under the intro when the message looked like an entry or was a photo
    ways: str  # {agree} {connect}: new here, or already on Telegram or the web
    start: str  # {agree}: under the summary, the one step that accepts it
    reminder: str  # {agree} {connect}: the next messages, with the summary just above
    claim_waiting: str  # {yes}: instead of the guide while a code they sent waits for "ya"


ID: Final = NewcomerLines(
    intro=(
        "Halo! *Yosan* mencatat pengeluaran dan menjawab pertanyaan soal uang Anda, langsung "
        "di WhatsApp."
    ),
    not_saved=(
        "Yang Anda kirim tadi *belum disimpan*: Yosan tidak menyimpan apa pun sebelum Anda "
        "setuju. Kirim lagi setelah mendaftar."
    ),
    ways=(
        "*Baru di sini?* Baca ringkasan di bawah, lalu balas *{agree}*.\n"
        f"*Sudah pakai Yosan di Telegram atau web?* Ambil kode di web ({WEB_CONNECT_PATH['id']}) "
        "atau di /web bot Telegram (tombol Hubungkan WhatsApp), lalu kirim "
        "*{connect} <kode>* ke sini."
    ),
    start="Balas *{agree}* untuk setuju dan mulai. Tidak ada yang disimpan sebelum itu.",
    reminder=(
        "Untuk mulai, balas *{agree}* (ringkasan ketentuannya ada di pesan sebelumnya). "
        "Sudah pakai Yosan di Telegram atau web? Kirim *{connect} <kode>*."
    ),
    claim_waiting=(
        "Kode yang Anda kirim masih menunggu: balas *{yes}* untuk menghubungkan WhatsApp ini "
        "ke akun Anda."
    ),
)

EN: Final = NewcomerLines(
    intro=(
        "Hi! *Yosan* keeps track of what you spend and answers questions about your money, "
        "right here in WhatsApp."
    ),
    not_saved=(
        "What you just sent *wasn't saved*: Yosan keeps nothing until you agree. Send it "
        "again once you've signed up."
    ),
    ways=(
        "*New here?* Read the summary below, then reply *{agree}*.\n"
        "*Already on Yosan in Telegram or on the web?* Get a code on the web "
        f"({WEB_CONNECT_PATH['en']}) or from /web in the Telegram bot (the Connect WhatsApp "
        "button), then send *{connect} <code>* here."
    ),
    start="Reply *{agree}* to accept and start. Nothing is kept until you do.",
    reminder=(
        "To start, reply *{agree}* (the summary of the terms is in the message before). "
        "Already on Yosan in Telegram or on the web? Send *{connect} <code>*."
    ),
    claim_waiting=(
        "The code you sent is still waiting: reply *{yes}* to connect this WhatsApp to your "
        "account."
    ),
)

JA: Final = NewcomerLines(
    intro="こんにちは！*Yosan* は WhatsApp で支出を記録し、お金についての質問に答えます。",
    not_saved=(
        "いま送られた内容は*保存されていません*。同意するまで Yosan は何も保管しません。"
        "登録したあとでもう一度送ってください。"
    ),
    ways=(
        "*はじめての方：* 下のまとめを読んで *{agree}* と返信してください。\n"
        f"*Telegram か Web ですでに Yosan をお使いの方：* Web（{WEB_CONNECT_PATH['ja']}）"
        "か Telegram ボットの /web（WhatsAppをつなぐ ボタン）でコードを受け取り、"
        "ここに *{connect} <コード>* と送ってください。"
    ),
    start="同意してはじめるには *{agree}* と返信してください。それまで何も保管しません。",
    reminder=(
        "はじめるには *{agree}* と返信してください（規約のまとめは前のメッセージにあります）。"
        "Telegram か Web ですでにお使いの方は *{connect} <コード>* と送ってください。"
    ),
    claim_waiting=(
        "送られたコードはまだ待機中です。この WhatsApp をアカウントにつなぐには *{yes}* と"
        "返信してください。"
    ),
)

NEWCOMER_LINES: Final[dict[Language, NewcomerLines]] = {"id": ID, "en": EN, "ja": JA}
