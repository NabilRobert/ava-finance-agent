"""What Telegram's bot remembers about photos that may be a plan's proof (D133), in memory:
the ones it asked about, until a button answers, and the albums known to be a proof.

An album arrives as one message per photo, and only the first has the caption. A restart
forgets both; the button then says to send the photo again.
"""

import secrets
from dataclasses import dataclass, field, replace
from typing import Final

MAX_KEPT: Final = 200  # questions, and albums; the oldest go first
MAX_FILES_ASKED: Final = 3  # as many as one payment keeps (payments/requests.py)


@dataclass(frozen=True)
class ProofQuestion:
    user_id: str
    file_ids: tuple[str, ...]
    caption: str | None  # None: no words came with it
    album: str | None  # Telegram's media_group_id; None: a photo on its own


@dataclass
class ProofMemory:
    questions: dict[str, ProofQuestion] = field(default_factory=dict[str, ProofQuestion])
    albums: dict[str, None] = field(default_factory=dict[str, None])

    def ask(self, question: ProofQuestion) -> str | None:
        """The new question's token. None: its album is being asked about, and this photo
        joined it."""
        for token, asked in self.questions.items():
            if question.album is not None and asked.album == question.album:
                files = (*asked.file_ids, *question.file_ids)[:MAX_FILES_ASKED]
                self.questions[token] = replace(asked, file_ids=files)
                return None
        token = secrets.token_hex(8)
        self.questions[token] = question
        _drop_oldest(self.questions)
        return token

    def take(self, token: str, user_id: str) -> ProofQuestion | None:
        """The question this button answers, once; None when it was answered or forgotten,
        or is someone else's."""
        asked = self.questions.get(token)
        if asked is None or asked.user_id != user_id:
            return None
        return self.questions.pop(token)

    def mark_album(self, album: str) -> None:
        self.albums[album] = None
        _drop_oldest(self.albums)

    def is_proof_album(self, album: str | None) -> bool:
        return album in self.albums

    def take_album(self, album: str | None) -> tuple[str, ...]:
        """The album's photos asked about before its caption came: they are proofs too."""
        for token, asked in self.questions.items():
            if album is not None and asked.album == album:
                return self.questions.pop(token).file_ids
        return ()


def _drop_oldest[Kept](kept: dict[str, Kept]) -> None:
    while len(kept) > MAX_KEPT:
        kept.pop(next(iter(kept)))
