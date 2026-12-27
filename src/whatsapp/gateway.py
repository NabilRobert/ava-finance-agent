"""The one interface between Yosan's WhatsApp chat and whatever carries its messages (D72).

Everything WhatsApp-specific sits behind this, so WAHA can be replaced without touching the
chat itself. Today waha.py is the only implementation. If Yosan moves to Meta's Cloud API
(W5's way out), it becomes a second one.

Copied from the finance tracker (financed-the-tracker, tracker/channel/gateway.py at
f9482b5). Changed for Yosan: a message says whether it carries media, the caption is its
text, media is fetched on request (`download_media`), and the session's status can be read
for the heartbeat. The tracker's file sending is gone: Yosan sends text only.
"""

import hashlib
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from typing import Literal, Protocol

# The Ava requests one message can bring, each with its own idempotency key: a message read
# as no entry is asked as a question next, and the two must not share a key.
type AvaRequest = Literal["draft", "ask", "holding", "save_holding"]


class SignatureCheck(StrEnum):
    VALID = "valid"
    MISSING = "missing"
    INVALID = "invalid"


@dataclass(frozen=True)
class Sender:
    """Who a signed webhook says this is. Nothing else may name a person."""

    whatsapp_id: str  # the LID when WAHA knows it, else `<number>@c.us`
    phone: str | None  # digits only, and only when WhatsApp gives them
    reply_to: str  # The address it came from, which is the one known to work.


@dataclass(frozen=True)
class IncomingMessage:
    message_id: str
    chat_id: str
    text: str | None  # the message, or a photo's caption; None when there is neither
    sent_at: datetime
    has_media: bool = False  # a photo, never downloaded until its draft is saved
    # Sent as a reply that quotes an earlier message (WAHA's `replyTo`): about that message,
    # which Yosan can't name, so a 👍 sent this way rates nothing (bug 140).
    is_quoting: bool = False

    def request_key(self, request: AvaRequest) -> str:
        """The Idempotency-Key for an Ava request this message brings: the same on every
        delivery of the message, so Ava answers WAHA's retry or a second copy with its first
        result instead of reading it or asking the model again. Hashed, since a WAHA message
        id holds the chat's number, and so any id fits Ava's 200-character limit."""
        digest = hashlib.sha256(self.message_id.encode()).hexdigest()
        return f"whatsapp:{request}:{digest}"


@dataclass(frozen=True)
class ChannelStopped:
    """The account stopped working: perhaps a ban, perhaps a protocol change (W2)."""

    status: str


@dataclass(frozen=True)
class Media:
    content: bytes
    content_type: str


class MalformedEventError(Exception):
    """A correctly signed event this code can't read."""


class MediaUnavailableError(Exception):
    """A message's media couldn't be fetched, or isn't a photo within the size limit."""


class Gateway(Protocol):
    def check_signature(self, body: bytes, headers: Mapping[str, str]) -> SignatureCheck: ...

    def read_event(self, event: object) -> IncomingMessage | ChannelStopped | None:
        """What an event (the webhook's parsed JSON, unchecked) means, or None for one the
        chat ignores."""
        ...

    async def identify(self, chat_id: str) -> Sender: ...

    async def lid_for_phone(self, phone: str) -> str | None:
        """The LID WAHA pairs with the number now, or None; raises when it can't say."""
        ...

    async def send_text(self, to: str, text: str) -> None: ...

    async def start_typing(self, chat_id: str) -> None:
        """Shows "typing…" in the chat until stop_typing or until it fades (D116). It isn't a
        message, so it takes no place in the reply pace."""
        ...

    async def stop_typing(self, chat_id: str) -> None: ...

    async def download_media(self, chat_id: str, message_id: str) -> Media: ...

    async def session_status(self) -> str: ...

    async def demands_api_key(self) -> bool: ...
