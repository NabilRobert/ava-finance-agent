"""The answer each chat was just given, so a 👍 or 👎 after it can rate it (D117), in memory.

A WhatsApp message carries no button data, so a thumb means "the answer above". It must
never reach an older one by surprise: any other message from the chat forgets the answer,
and so do an hour and a restart. A thumb leaves it, so a second one changes the rating.
"""

import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Final

from bot.people import keep_newest

MAX_CHATS: Final = 2000  # as many as ChatState remembers of everything else
# Time to read an answer, check it against one's own records and come back. Later than this,
# a lone 👍 is more likely about something else.
RECENT_ANSWER_SECONDS: Final = 60 * 60


@dataclass(frozen=True)
class RecentAnswer:
    request_id: str  # Ava's id for the question, which the rating names
    answered_at: float


@dataclass
class RecentAnswers:
    clock: Callable[[], float] = time.monotonic
    kept: dict[str, RecentAnswer] = field(default_factory=dict[str, RecentAnswer])

    def keep(self, chat_id: str, request_id: str) -> None:
        keep_newest(self.kept, chat_id, RecentAnswer(request_id, self.clock()), MAX_CHATS)

    def forget(self, chat_id: str) -> None:
        self.kept.pop(chat_id, None)

    def request_id_of(self, chat_id: str) -> str | None:
        """The question just answered in this chat; None when a thumb has nothing to rate."""
        answer = self.kept.get(chat_id)
        if answer is None or self.clock() - answer.answered_at >= RECENT_ANSWER_SECONDS:
            return None
        return answer.request_id
