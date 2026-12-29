"""What a chat remembers after a plan answer (D147, R22): the topic just answered, or that
the menu was shown, in memory only and for FOLLOW_UP_SECONDS. No message is kept.

The next message takes it, whatever that message is, so it never outlives one turn: a
follow-up ("kalau 6 bulan?") or a pick from the menu ("2") is read against it, and any
other message simply finds it gone. Both chats keep one each, by user id.
"""

from dataclasses import dataclass, field
from typing import Final

from ava.parsing.plan_questions import PlanTopic
from bot.kept import keep_newest

FOLLOW_UP_SECONDS: Final = 10 * 60  # as WhatsApp's open questions (plan_state.py)
MAX_PEOPLE: Final = 500  # remembered at once; the oldest go first


@dataclass(frozen=True)
class LastPlanAnswer:
    # The topic answered; None when the answer was the menu, so the reply may pick from it.
    topic: PlanTopic | None
    at: float  # seconds on the chat's own clock


@dataclass
class PlanMemory:
    last: dict[str, LastPlanAnswer] = field(default_factory=dict[str, LastPlanAnswer])

    def keep(self, user_id: str, topic: PlanTopic | None, now: float) -> None:
        keep_newest(self.last, user_id, LastPlanAnswer(topic, now), MAX_PEOPLE)

    def take(self, user_id: str, now: float) -> LastPlanAnswer | None:
        """The last plan answer, if it was recent; gone either way, so it lasts one message."""
        last = self.last.pop(user_id, None)
        if last is None or now - last.at > FOLLOW_UP_SECONDS:
            return None
        return last
