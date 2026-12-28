"""What the WhatsApp service remembers about photos that may be a plan's proof (D133), in
memory: the ones it asked about, and when a person's last proof was sent.

WhatsApp delivers an album as one message per photo, with the caption on the first and
nothing that ties them together. They are sent in the same moment, so a photo with no words
within ALBUM_SECONDS of one that was asked about, or kept as a proof, belongs with it.
"""

from dataclasses import dataclass, field, replace
from datetime import datetime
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


def _is_same_moment(sent_at: datetime, message: IncomingMessage) -> bool:
    if message.text is not None:  # an album's other photos have no words
        return False
    return abs((message.sent_at - sent_at).total_seconds()) <= ALBUM_SECONDS
