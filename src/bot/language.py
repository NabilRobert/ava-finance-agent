"""Which language the bot speaks to a person: Telegram's language for them (D41).

Telegram sends the app's language with every update. Ava keeps the latest one too
(bot/people.py), only so the daily summary, sent with no update to read, is in it (D42).
Japanese and Indonesian get their own words; everything else gets English.
"""

from typing import Literal

from aiogram.types import User

Language = Literal["en", "id", "ja"]
LANGUAGES: tuple[Language, ...] = ("en", "id", "ja")


def language_of(who: User | None) -> Language:
    code = ((who.language_code if who else None) or "").lower()
    if code.startswith("id"):
        return "id"
    if code.startswith("ja"):
        return "ja"
    return "en"
