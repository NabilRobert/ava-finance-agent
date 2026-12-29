"""What the WhatsApp service remembers about a plan, in memory: the photos it asked about as
a proof and when the last one was sent (D133), and a sign-up's open question (D148).

WhatsApp delivers an album as one message per photo, with the caption on the first and
nothing that ties them together. They are sent in the same moment, so a photo with no words
within ALBUM_SECONDS of one that was asked about, or kept as a proof, belongs with it.
"""

from dataclasses import dataclass, field, replace
from datetime import datetime
from enum import StrEnum
from typing import Final

from bot.people import keep_newest
from whatsapp.gateway import IncomingMessage

ALBUM_SECONDS: Final = 10
QUESTION_SECONDS: Final = 10 * 60  # as a report's questions (chat_state.py)
MAX_PEOPLE: Final = 200  # with a proof on its way at once; the oldest go first
MAX_FILES_ASKED: Final = 3  # as many as one payment keeps (payments/requests.py)


@dataclass(frozen=True)
class ProofQuestion:
    messages: tuple[IncomingMessage, ...]  # the photos, the captioned one first
    asked_at: float  # seconds on the service's own clock


@dataclass
class ProofMemory:
    questions: dict[str, ProofQuestion] = field(default_factory=dict[str, ProofQuestion])
    kept_at: dict[str, datetime] = field(default_factory=dict[str, datetime])

    def ask(self, user_id: str, message: IncomingMessage, now: float) -> None:
        keep_newest(self.questions, user_id, ProofQuestion((message,), now), MAX_PEOPLE)

    def join_question(self, user_id: str, message: IncomingMessage) -> bool:
        """Whether the photo is of the album just asked about; it is then kept with it."""
        asked = self.questions.get(user_id)
        if asked is None or not _is_same_moment(asked.messages[0].sent_at, message):
            return False
        messages = (*asked.messages, message)[:MAX_FILES_ASKED]
        self.questions[user_id] = replace(asked, messages=messages)
        return True

    def take_question(self, user_id: str, now: float) -> ProofQuestion | None:
        """The open question, which closes; None when there is none or it ran out."""
        asked = self.questions.pop(user_id, None)
        if asked is None or now - asked.asked_at >= QUESTION_SECONDS:
            return None
        return asked

    def mark_kept(self, user_id: str, message: IncomingMessage) -> None:
        keep_newest(self.kept_at, user_id, message.sent_at, MAX_PEOPLE)

    def is_same_album(self, user_id: str, message: IncomingMessage) -> bool:
        """Whether the photo was sent with the person's last proof."""
        kept_at = self.kept_at.get(user_id)
        return kept_at is not None and _is_same_moment(kept_at, message)


class SignUpStep(StrEnum):
    """What a sign-up in the chat asked last (whatsapp/plan_sign_up.py)."""

    LENGTH = "length"  # how many months
    CONFIRM = "confirm"  # "ya" to the price
    NUMBER = "number"  # a contact number, or "ya" to one offered (plan_number_step.py)
    MADE = "made"  # nothing: the request was just made, and a second "ya" may follow


@dataclass(frozen=True)
class SignUpQuestion:
    step: SignUpStep
    asked_at: float  # seconds on the service's own clock
    months: int | None  # the length whose price was said; None while none was
    # That price as it was said, for "ya" to make the request only at it (bug 192); None as
    # `months`.
    amount_minor: int | None
    currency: str | None
    # The contact number "ya" would save (D153); None at any other step, and while there is
    # none to offer. Left out of the repr, so it can't reach a log line.
    offered_number: str | None = field(default=None, repr=False)

    def is_old(self, now: float) -> bool:
        return now - self.asked_at >= QUESTION_SECONDS


@dataclass
class SignUpMemory:
    """The question each chat was asked last, for its very next message. An old one is kept
    until then, so a late "ya" is told so rather than saving a draft from before."""

    questions: dict[str, SignUpQuestion] = field(default_factory=dict[str, SignUpQuestion])
    # The message that last took a question, and which. When its reply failed WAHA sends it
    # again, and it must answer the same question, not name an amount or drop a draft.
    taken: dict[str, tuple[str, SignUpQuestion]] = field(
        default_factory=dict[str, tuple[str, SignUpQuestion]]
    )

    def ask(self, chat_id: str, question: SignUpQuestion) -> None:
        keep_newest(self.questions, chat_id, question, MAX_PEOPLE)

    def take(self, message: IncomingMessage) -> SignUpQuestion | None:
        """The question this message comes after, which closes; None when there is none."""
        chat_id, question = message.chat_id, self.questions.pop(message.chat_id, None)
        taken = self.taken.get(chat_id)
        if taken is not None and taken[0] == message.message_id:
            return taken[1]
        if question is not None:
            keep_newest(self.taken, chat_id, (message.message_id, question), MAX_PEOPLE)
        return question


def _is_same_moment(sent_at: datetime, message: IncomingMessage) -> bool:
    if message.text is not None:  # an album's other photos have no words
        return False
    return abs((message.sent_at - sent_at).total_seconds()) <= ALBUM_SECONDS
