"""The one reply while an account is frozen for not paying (D160), in each chat.

WhatsApp takes payments, so it says how to pay there. Telegram takes none (D140): it only
points to the web. {frozen_on} is a day written out, and {on_deletion_day} is " 7 April 2027"
or nothing when no day can be named (bot/plan_lines.py: on_deletion_day); {paket_page},
{account_page} and {export_button} are the web's own names (bot/plan_answer_texts, [names]);
{renew_word} is what starts a payment on WhatsApp (ava/parsing/plan_words.py).
The account paused at the person's request has its own line, Lines.frozen (D102).
"""

from typing import Final

from bot.language import Language
from bot.plan_texts import Channel

ENGLISH: Final[dict[Channel, str]] = {
    "whatsapp": "Your account has been frozen since {frozen_on} because its time ended, so this "
    "message wasn't recorded or answered. If it isn't paid for, the account and all its data are "
    "deleted{on_deletion_day}. To pay, send “{renew_word}”. To download your data, send “web”, "
    "then open “{account_page}” and “{export_button}”.",
    "telegram": "Your account has been frozen since {frozen_on} because its time ended, so this "
    "message wasn't recorded or answered. If it stays that way, the account and all its data are "
    "deleted{on_deletion_day}. To open it again or download your data, send “/web”, then open the "
    "{paket_page} or {account_page} page.",
}
UNPAID_LINES: Final[dict[Language, dict[Channel, str]]] = {
    "id": {
        "whatsapp": "Akunmu dibekukan sejak {frozen_on} karena masa pakainya habis, jadi pesan "
        "ini tidak dicatat atau dijawab. Kalau belum dibayar, akun dan semua datanya "
        "dihapus{on_deletion_day}. Untuk membayar, kirim “{renew_word}”. Untuk mengunduh datamu, "
        "kirim “web”, lalu buka “{account_page}” dan “{export_button}”.",
        "telegram": "Akunmu dibekukan sejak {frozen_on} karena masa pakainya habis, jadi pesan "
        "ini tidak dicatat atau dijawab. Kalau tetap begitu, akun dan semua datanya "
        "dihapus{on_deletion_day}. Untuk membukanya lagi atau mengunduh datamu, kirim “/web”, "
        "lalu buka halaman {paket_page} atau {account_page}.",
    },
    "en": ENGLISH,
    # Japanese is off (D154): the English words until it is offered again.
    "ja": ENGLISH,
}
