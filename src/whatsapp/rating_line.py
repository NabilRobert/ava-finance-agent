"""The line under the day's first answer that says it can be rated (D128).

Telegram and the web have buttons under an answer; on WhatsApp nothing shows that 👍 or 👎
rates it (ratings.py). So one answer a day ends with a line saying so: the first a thumb can
really rate, and none once the person has rated one that day. "The day" is the person's own,
as for their entries: Ava names it (`today` on ChatPersonJson).

The line joins the reply after the answer came back from Ava, so it's never in the kept
answer, the cache or the chat history.

Who was told is kept in memory only: a restart may show the line once more that day. A rating
given on Telegram or the web isn't known here.
"""

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Final

from ava.ask.router import is_refused, is_small_talk
from ava_client.whatsapp import ChatPersonJson
from bot.language import Language
from bot.people import keep_newest

MAX_PEOPLE: Final = 2000  # as many as ChatState remembers of everything else

# "Send", never "reply": a thumb sent as a reply quoting the answer rates nothing (bug 140).
RATING_LINES: Final[dict[Language, str]] = {
    "en": "Was this answer helpful? Send 👍 or 👎",
    "id": "Jawabannya membantu? Kirim 👍 atau 👎",
    "ja": "この回答は役に立ちましたか？👍 か 👎 を送ってください",
}


@dataclass
class RatingInvitations:
    # Chats whose reply being written holds an answer the line may go under.
    open_chats: set[str] = field(default_factory=set[str])
    # The day each person last saw the line or rated an answer, by user id ("2026-12-27").
    settled_on: dict[str, str] = field(default_factory=dict[str, str])

    def open(self, chat_id: str) -> None:
        self.open_chats.add(chat_id)

    def take(self, chat_id: str) -> bool:
        """Whether this turn's reply may carry the line; asking closes it."""
        is_open = chat_id in self.open_chats
        self.open_chats.discard(chat_id)
        return is_open

    def settle(self, user_id: str, day: str) -> None:
        keep_newest(self.settled_on, user_id, day, MAX_PEOPLE)


def is_worth_rating(question: str, done: Mapping[str, object], is_repeat: bool) -> bool:
    """Whether the line may go under this answer. Not under one Ava warned about, which it
    counts as failed and never lets anyone rate; nor small talk or a fixed refusal; nor an
    answer given before, sent again for a retried message or from the cache."""
    is_old = is_repeat or done.get("is_cached") is True
    is_tied = done.get("is_grounded") is True
    return is_tied and not is_old and not is_small_talk(question) and not is_refused(question)


def with_rating_line(
    invitations: RatingInvitations,
    person: ChatPersonJson,
    chat_id: str,
    texts: list[str],
    language: Language,
) -> list[str]:
    """The reply, its last text ending with the line when this is the day's first answer."""
    user_id, today = str(person["user_id"]), person["today"]
    is_open = invitations.take(chat_id)
    if not is_open or not texts or invitations.settled_on.get(user_id) == today:
        return texts
    invitations.settle(user_id, today)
    return [*texts[:-1], f"{texts[-1]}\n\n{RATING_LINES[language]}"]
