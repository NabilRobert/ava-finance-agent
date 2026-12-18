"""Per-person limits (D38, rule 12), after the tracker's `tracker/channel/ratelimit.py` on
main, on the same `limits` library mcp-security-gateway uses.

Each person may ask 10 questions and write 30 entries in any 10 minutes: generous for a
person, a wall for a script. Past it the request is refused as `rate_limited` (429) and
recorded like any refusal. Counts live in memory, so a restart resets them; that's fine
for limits this far above real use. A repeat of a request already answered (the same
idempotency key) never counts: it is answered before the limit is checked.
"""

import uuid
from typing import Final

from limits import RateLimitItem, RateLimitItemPerHour, RateLimitItemPerMinute
from limits.storage import MemoryStorage
from limits.strategies import MovingWindowRateLimiter
from pydantic_settings import BaseSettings, SettingsConfigDict

from ava.gates import RefusedError
from ava.metadata.vocabulary import RefusalReason

WINDOW_MINUTES: Final = 10
QUESTIONS_PER_WINDOW: Final = 10
ENTRIES_PER_WINDOW: Final = 30
EXPORTS_PER_WINDOW: Final = 3  # each one opens every receipt: heavy, and rarely wanted twice


class LimitSettings(BaseSettings):
    """The question limit, which a benchmark lifts (`AVA_QUESTIONS_PER_WINDOW`): it asks each
    synthetic person far more than 10 questions and measures speed, not this wall."""

    model_config = SettingsConfigDict(env_prefix="AVA_", env_file=".env", extra="ignore")

    questions_per_window: int = QUESTIONS_PER_WINDOW


class PersonLimits:
    def __init__(
        self,
        questions: int = QUESTIONS_PER_WINDOW,
        entries: int = ENTRIES_PER_WINDOW,
        exports: int = EXPORTS_PER_WINDOW,
    ) -> None:
        self._questions = RateLimitItemPerMinute(questions, WINDOW_MINUTES)
        self._entries = RateLimitItemPerMinute(entries, WINDOW_MINUTES)
        self._exports = RateLimitItemPerMinute(exports, WINDOW_MINUTES)
        self._limiter = MovingWindowRateLimiter(MemoryStorage())

    async def admit_question(self, user_id: uuid.UUID) -> None:
        await self._admit(self._questions, user_id, "question")

    async def admit_entry(self, user_id: uuid.UUID) -> None:
        await self._admit(self._entries, user_id, "entry")

    async def admit_export(self, user_id: uuid.UUID) -> None:
        await self._admit(self._exports, user_id, "export")

    async def _admit(self, limit: RateLimitItem, user_id: uuid.UUID, kind: str) -> None:
        if not self._limiter.hit(limit, str(user_id), kind):
            raise RefusedError(RefusalReason.RATE_LIMITED)


class HourlyLimit:
    """At most `per_hour` of one kind of request per person in any hour, in memory like the
    limits above."""

    def __init__(self, per_hour: int, kind: str) -> None:
        self._limit = RateLimitItemPerHour(per_hour)
        self._kind = kind
        self._limiter = MovingWindowRateLimiter(MemoryStorage())

    def admit(self, user_id: uuid.UUID) -> bool:
        return self._limiter.hit(self._limit, str(user_id), self._kind)
