"""Whose "bukan saya" is open, and what it answers (D92, D117), in memory.

An email notice, a password notice and a sign-in notice each open the question for a day.
They are kept apart because they end differently: a sign-in's "bukan saya" signs every
browser out, a password's also removes the password, and an email's removes the email with
its password (bug 138b). With several open, the strongest wins, since it does everything
the others do. A restart forgets them all.
"""

import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Final, Literal

from bot.people import keep_newest

type NotMeKind = Literal["email", "password", "sign_in"]
STRONGEST_FIRST: Final[tuple[NotMeKind, ...]] = ("email", "password", "sign_in")
MAX_PEOPLE: Final = 2000  # of each kind, as many as ChatState remembers
# Long enough to read the notice and answer, short enough that a stray "bukan saya" weeks
# later signs nobody out.
NOT_ME_QUESTION_SECONDS: Final = 24 * 60 * 60


def _nobody_asked() -> dict[NotMeKind, dict[str, float]]:
    return {"email": {}, "password": {}, "sign_in": {}}


@dataclass
class NotMeQuestions:
    clock: Callable[[], float] = time.monotonic
    # When each person was last told, by user id, for each kind of notice.
    asked: dict[NotMeKind, dict[str, float]] = field(default_factory=_nobody_asked)

    def ask(self, user_id: str, kind: NotMeKind) -> None:
        keep_newest(self.asked[kind], user_id, self.clock(), MAX_PEOPLE)

    def open_kind(self, user_id: str) -> NotMeKind | None:
        """What this person's "bukan saya" answers now; None when they were told of nothing
        in the last day. It stays open until `close`, so a failed answer can be retried."""
        for kind in STRONGEST_FIRST:
            asked_at = self.asked[kind].get(user_id)
            if asked_at is not None and self.clock() - asked_at < NOT_ME_QUESTION_SECONDS:
                return kind
        return None

    def close(self, user_id: str) -> None:
        for people in self.asked.values():
            people.pop(user_id, None)
