"""The announcements' fixed words (D142), and which text a reader gets.

Indonesian is always written; English and Japanese may be left out, since an urgent
maintenance notice can't wait for a translation. A reader gets their own language when it
was written, else the next one in their fallback list.
"""

from enum import StrEnum
from typing import Final

from ava.agreement import Language

type TextLanguage = Language  # the languages Yosan speaks

MAX_TITLE_CHARS: Final = 80  # one line in the bell and a chat's first line
MAX_BODY_CHARS: Final = 600  # well under Telegram's 4,096, so one message holds it
# What a reader gets when their own language wasn't written: Japanese readers are likelier
# to read English than Indonesian.
FALLBACKS: Final[dict[TextLanguage, tuple[TextLanguage, ...]]] = {
    "id": ("id",),
    "en": ("en", "id"),
    "ja": ("ja", "en", "id"),
}


class AnnouncementKind(StrEnum):
    """Small goes to the bell only; big and maintenance also to the chats."""

    SMALL = "small"
    BIG = "big"
    MAINTENANCE = "maintenance"


CHAT_KINDS: Final = (AnnouncementKind.BIG, AnnouncementKind.MAINTENANCE)


class AnnouncementState(StrEnum):
    DRAFT = "draft"
    LIVE = "live"
    ENDED = "ended"  # a maintenance notice past its end time
    TAKEN_DOWN = "taken_down"


class ChatChannel(StrEnum):
    TELEGRAM = "telegram"
    WHATSAPP = "whatsapp"


class DeliveryOutcome(StrEnum):
    SENT = "sent"
    GONE = "gone"  # Telegram can't reach them for good (blocked the bot): not tried again


def shown_language(reader: TextLanguage, written: set[TextLanguage]) -> TextLanguage:
    """The language of the text this reader gets, of those written (Indonesian always is)."""
    for language in FALLBACKS[reader]:
        if language in written:
            return language
    return "id"
