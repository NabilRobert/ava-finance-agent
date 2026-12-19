"""What the WhatsApp service remembers between messages, in memory (D69).

WhatsApp replies carry no button data, so "ya" can only mean "the newest draft". Each person
has at most one open draft here: a new entry replaces it, which closes the older question
(the finance tracker's rule). Drafts themselves live in Ava, so a restart only forgets which
one "ya" points to; the person writes the entry again.

Also kept: the chats just asked "Reply YA" to connect, so their "ya" connects rather than
saves, and the message ids already answered, so WAHA sending a message twice gets one reply.
Every dict is bounded (`keep_newest`), so a flood can't grow memory.
"""

import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Final

from ava.whatsapp_connect import CONNECT_CODE_LIFETIME
from bot.people import keep_newest

MAX_PEOPLE: Final = 2000
MAX_SEEN_MESSAGES: Final = 5000


@dataclass(frozen=True)
class Photo:
    """Where a draft's photo is, so it's fetched from WAHA only when the draft is saved."""

    chat_id: str
    message_id: str


@dataclass(frozen=True)
class OpenDraft:
    draft_id: str
    card: str  # the card's plain text: "Not saved" keeps it in view
    amount_choices: tuple[int, ...] = ()  # set while Yosan asks which amount was meant
    photo: Photo | None = None
    choices_text: str = ""  # "Reply with its number:" and the amounts, as sent


@dataclass
class ChatState:
    clock: Callable[[], float] = time.monotonic
    drafts: dict[str, OpenDraft] = field(default_factory=dict[str, OpenDraft])
    asked_to_connect: dict[str, float] = field(default_factory=dict[str, float])
    seen: dict[str, None] = field(default_factory=dict[str, None])

    def keep_draft(self, user_id: str, draft: OpenDraft) -> None:
        keep_newest(self.drafts, user_id, draft, MAX_PEOPLE)

    def take_draft(self, user_id: str) -> OpenDraft | None:
        return self.drafts.pop(user_id, None)

    def ask_to_connect(self, whatsapp_id: str) -> None:
        keep_newest(self.asked_to_connect, whatsapp_id, self.clock(), MAX_PEOPLE)

    def is_asked_to_connect(self, whatsapp_id: str) -> bool:
        asked_at = self.asked_to_connect.get(whatsapp_id)
        lifetime = CONNECT_CODE_LIFETIME.total_seconds()
        return asked_at is not None and self.clock() - asked_at < lifetime

    def forget_connect(self, whatsapp_id: str) -> None:
        self.asked_to_connect.pop(whatsapp_id, None)

    def is_seen(self, message_id: str) -> bool:
        return message_id in self.seen

    def mark_seen(self, message_id: str) -> None:
        keep_newest(self.seen, message_id, None, MAX_SEEN_MESSAGES)
