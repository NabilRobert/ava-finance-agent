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
from bot.plan_lines import on_deletion_day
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


# After a payment turned down or an approval undone, when the account is frozen: the reply's own
# words, with the new deletion day.
STILL_FROZEN_EN: Final[dict[Channel, str]] = {
    "whatsapp": "Your account is frozen. If it isn't paid for, the account and all its data are "
    "deleted{on_deletion_day}.",
    "telegram": "Your account is frozen. If it stays that way, the account and all its data are "
    "deleted{on_deletion_day}.",
}
STILL_FROZEN: Final[dict[Language, dict[Channel, str]]] = {
    "id": {
        "whatsapp": "Akunmu dibekukan. Kalau belum dibayar, akun dan semua datanya "
        "dihapus{on_deletion_day}.",
        "telegram": "Akunmu dibekukan. Kalau tetap begitu, akun dan semua datanya "
        "dihapus{on_deletion_day}.",
    },
    "en": STILL_FROZEN_EN,
    "ja": STILL_FROZEN_EN,  # as above
}


def still_frozen(language: Language, channel: Channel, deleted_on: str | None) -> list[str]:
    """The line to add, with the day (an ISO date). None: the account isn't frozen for not
    paying, or no day can be named, so nothing is added."""
    if deleted_on is None:
        return []
    # English words also stand in for Japanese, so the day is written the same way.
    day_language = "en" if language == "ja" else language
    line = STILL_FROZEN[language][channel]
    return [line.format(on_deletion_day=on_deletion_day(deleted_on, day_language))]
