"""Which language the bot speaks to a person: the one they chose in the first setup (D43),
else Telegram's language for them (D41).

Telegram sends the app's language with every update. Ava keeps the latest one too
(bot/people.py), so the daily summary, sent with no update to read, is in it (D42). A
language chosen in the setup wins over both: Ava returns it with every person lookup, and
the bot keeps it here by Telegram id. A restart forgets it only until the person's next
message, whose lookup brings it back. Indonesian gets its own words; everything else gets
English. Japanese has its words too, but is switched off (D154): the bot speaks and offers
only Ava's `offered_languages`, so a Japanese Telegram is answered in English. Telegram's
own code still goes to Ava as it is, so nothing saved changes.
"""

from typing import Literal

from aiogram.types import User

from ava import offered_languages

Language = Literal["en", "id", "ja"]
LANGUAGES: tuple[Language, ...] = ("en", "id", "ja")

_chosen: dict[int, Language] = {}


def offered() -> tuple[Language, ...]:
    """The languages a person may choose or be answered in, in the bot's order. Read on each
    call, from Ava's one list (D154)."""
    return tuple(code for code in LANGUAGES if offered_languages.is_offered(code))


def remember_chosen(telegram_user_id: int, language: str | None) -> None:
    """Keeps (or forgets) the language a person chose, as Ava last said."""
    for known in offered():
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
    """The language the bot speaks to the person: chosen, else Telegram's, if offered."""
    if who is not None and who.id in _chosen:
        return _chosen[who.id]
    return offered_languages.offered_or_fallback(telegram_language(who))
