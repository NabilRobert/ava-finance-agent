"""Which languages Yosan offers people (D154): Indonesian and English, Japanese switched off.

Japanese isn't deleted: its texts, words and tests all stay, and `agreement.Language` still
names the three languages Yosan has texts in. This list only says which of them a person is
offered, on the web, Telegram and WhatsApp. Putting "ja" back in OFFERED_LANGUAGES brings
Japanese back everywhere (tests/ava/test_offered_languages.py proves it).

A choice is offered only from this list. A language already saved is never changed: someone
saved as Japanese is answered in FALLBACK_LANGUAGE (`offered_or_fallback`) and has Japanese
again the day it comes back. This module imports nothing heavy, so the bot and the web
back end read it too; the web's page gets it from /api/me.
"""

from typing import Final

from ava.agreement import Language

OFFERED_LANGUAGES: Final[tuple[Language, ...]] = ("id", "en")
FALLBACK_LANGUAGE: Final[Language] = "en"  # as the bot's replies.lines_in and chat_notice


def is_offered(language: object) -> bool:
    """Whether a person may choose this language, or be answered in it."""
    return language in OFFERED_LANGUAGES


def offered_choice[Choice: str | None](language: Choice) -> Choice:
    """A request's language as it came, when it is offered or None; for a Pydantic validator,
    so a page or button from before D154 is refused with a 422 that says why."""
    if language is not None and not is_offered(language):
        offered = ", ".join(OFFERED_LANGUAGES)
        message = f"{language!r} isn't offered now: choose one of {offered}"
        raise ValueError(message)
    return language


def offered_or_fallback(stored: object) -> Language:
    """The language to answer someone in: theirs when it is offered, else English."""
    for offered in OFFERED_LANGUAGES:
        if stored == offered:
            return offered
    return FALLBACK_LANGUAGE
