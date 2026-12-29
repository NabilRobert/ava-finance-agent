"""Which language the bot speaks to a person: the one they chose in the first setup (D43),
else Telegram's language for them (D41).

Telegram sends the app's language with every update. Ava keeps the latest one too
(bot/people.py), so the daily summary, sent with no update to read, is in it (D42). A
language chosen in the setup wins over both: Ava returns it with every person lookup, and
the bot keeps it here by Telegram id. A restart forgets it only until the person's next
message, whose lookup brings it back. Indonesian gets its own words; everything else gets
English. Japanese has its words too, but is offered only while Ava's AVA_JAPANESE_ON is set
(D154): the bot asks Ava when it starts (`take_offered`) and until then offers Indonesian and
English, so a Japanese Telegram is answered in English. Telegram's own code still goes to Ava
as it is, so nothing saved changes.
"""

from collections.abc import Sequence
from typing import Literal

from aiogram.types import User

from ava.offered_languages import BASE_LANGUAGES, FALLBACK_LANGUAGE
from ava_client import AvaClient
from ava_client.languages import offered_languages

Language = Literal["en", "id", "ja"]
LANGUAGES: tuple[Language, ...] = ("en", "id", "ja")

_chosen: dict[int, Language] = {}
_offered: list[Language] = [code for code in LANGUAGES if code in BASE_LANGUAGES]


def offered() -> tuple[Language, ...]:
    """The languages a person may choose or be answered in, in the bot's order: Ava's list
    (D154), as `take_offered` last kept it."""
    return tuple(_offered)


def take_offered(languages: Sequence[str]) -> None:
    """Keeps Ava's offered languages (GET /v1/languages), for WhatsApp too."""
    _offered[:] = [code for code in LANGUAGES if code in languages]


async def ask_ava_for_languages(client: AvaClient) -> None:
    """At start: Ava's offered languages, kept for every reply after; Indonesian and English
    when Ava can't say, until the next start."""
    answer = await offered_languages(client)
    if answer is not None:
        take_offered(answer["languages"])


def offered_or_fallback(language: Language) -> Language:
    return language if language in _offered else FALLBACK_LANGUAGE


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
    return offered_or_fallback(telegram_language(who))
