"""Which language the bot speaks to a person: the one they chose in the first setup (D43),
else Telegram's language for them (D41).

Telegram sends the app's language with every update. Ava keeps the latest one too
(bot/people.py), so the daily summary, sent with no update to read, is in it (D42). A
language chosen in the setup wins over both: Ava returns it with every person lookup, and
the bot keeps it here by Telegram id. A restart forgets it only until the person's next
message, whose lookup brings it back. Japanese and Indonesian get their own words;
everything else gets English.
"""

from typing import Literal

from aiogram.types import User

Language = Literal["en", "id", "ja"]
LANGUAGES: tuple[Language, ...] = ("en", "id", "ja")

_chosen: dict[int, Language] = {}


def remember_chosen(telegram_user_id: int, language: str | None) -> None:
    """Keeps (or forgets) the language a person chose, as Ava last said."""
    for known in LANGUAGES:
        if language == known:
            _chosen[telegram_user_id] = known
            return
    _chosen.pop(telegram_user_id, None)


def forget_all_chosen() -> None:
    """For tests: what a restart does."""
    _chosen.clear()


def telegram_language(who: User | None) -> Language:
    """Telegram's language for the person, what Ava keeps for the night-time summary."""
    code = ((who.language_code if who else None) or "").lower()
    if code.startswith("id"):
        return "id"
    if code.startswith("ja"):
        return "ja"
    return "en"


def language_of(who: User | None) -> Language:
    if who is not None and who.id in _chosen:
        return _chosen[who.id]
    return telegram_language(who)
