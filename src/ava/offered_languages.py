"""Which languages Yosan offers people (D154): Indonesian and English, and Japanese only while
AVA_JAPANESE_ON is set.

Japanese is switched off, not deleted: its texts, words and tests all stay, and
`agreement.Language` still names the three languages Yosan has texts in. The setting is off
when unset, so turning Japanese back on is one line in the server's .env and a restart. Only
Ava reads it: `create_app` calls `switch_japanese`, and Telegram, WhatsApp and the web ask
Ava for the list (GET /v1/languages) when they start.

A choice is offered only from this list. A language already saved is never changed: someone
saved as Japanese is answered in FALLBACK_LANGUAGE (`offered_or_fallback`) and has Japanese
again the day it comes back.
"""

from dataclasses import dataclass
from typing import Annotated, Final

from pydantic import AfterValidator
from sqlalchemy import ColumnElement, case, literal, null

from ava.agreement import Language
from ava.content.tables import users

BASE_LANGUAGES: Final[tuple[Language, ...]] = ("id", "en")  # always offered
JAPANESE: Final[Language] = "ja"
FALLBACK_LANGUAGE: Final[Language] = "en"  # as the bot's replies.lines_in and chat_notice


@dataclass
class _Offer:
    """The one place the switch is kept, set once when Ava starts."""

    languages: tuple[Language, ...] = BASE_LANGUAGES


_OFFER = _Offer()


def switch_japanese(is_on: bool) -> None:
    """Offers Japanese, or stops offering it; `create_app` calls it with the setting."""
    _OFFER.languages = (*BASE_LANGUAGES, JAPANESE) if is_on else BASE_LANGUAGES


def offered_languages() -> tuple[Language, ...]:
    return _OFFER.languages


def is_offered(language: object) -> bool:
    """Whether a person may choose this language, or be answered in it."""
    return language in _OFFER.languages


def offered_choice[Choice: str | None](language: Choice) -> Choice:
    """A request's language as it came, when it is offered or None; for a Pydantic validator,
    so a page or button from before D154 is refused with a 422 that says why."""
    if language is not None and not is_offered(language):
        offered = ", ".join(_OFFER.languages)
        message = f"{language!r} isn't offered now: choose one of {offered}"
        raise ValueError(message)
    return language


def offered_or_fallback(stored: object) -> Language:
    """The language to answer someone in: theirs when it is offered, else English."""
    for offered in _OFFER.languages:
        if stored == offered:
            return offered
    return FALLBACK_LANGUAGE


# A page's language for an email and the account it may open: the fallback for one not offered,
# so a tab opened before Japanese went off still gets its code, in English (bug 204).
OfferedOrFallback = Annotated[Language, AfterValidator(offered_or_fallback)]


def handed_out_language() -> ColumnElement[object]:
    """users.language as Ava hands it to the chats and pages (D154): a saved language not
    offered now reads as the fallback, and None (never saved) stays None. Built when the
    query is, so it follows the switch; the saved value never changes (bug 203)."""
    language = users.c.language
    return case(
        (language.is_(None), null()),
        (language.in_(_OFFER.languages), language),
        else_=literal(FALLBACK_LANGUAGE),
    ).label("language")
