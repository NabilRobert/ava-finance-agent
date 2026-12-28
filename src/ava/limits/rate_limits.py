"""Per-person limits (D38, rule 12), after the tracker's `tracker/channel/ratelimit.py` on
main, on the same `limits` library mcp-security-gateway uses.

Each person may ask 10 questions and write 30 entries in any 10 minutes: generous for a
person, a wall for a script. Past it the request is refused as `rate_limited` (429) and
recorded like any refusal. Those counts live in memory, so a restart resets them; that's
fine for a burst guard.

The 30 questions a day (D66) are counted in Postgres instead, from the requests table
since the person's own local midnight: every deploy is a restart, and a count in memory
would hand everyone 30 more each time. Past it the question is refused as `daily_limit`,
"back tomorrow". Refused questions don't count, nor does small talk (a greeting, thanks,
no words: D112), which nothing pays for. A repeat of a request already answered
(the same idempotency key) never counts: it is answered before any limit is checked.
"""

import uuid
from datetime import datetime, time
from typing import Final
from zoneinfo import ZoneInfo

from limits import RateLimitItem, RateLimitItemPerHour, RateLimitItemPerMinute
from limits.storage import MemoryStorage
from limits.strategies import MovingWindowRateLimiter
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import Exists, exists, func, select
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.content.tables import users
from ava.metadata.tables import request_routes, requests
from ava.metadata.vocabulary import SMALL_TALK_ROUTES, RefusalReason, RequestKind, RequestStatus
from ava.people.approvals import DEFAULT_TIME_ZONE
from ava.request.gates import RefusedError

WINDOW_MINUTES: Final = 10
QUESTIONS_PER_WINDOW: Final = 10
ENTRIES_PER_WINDOW: Final = 30
EXPORTS_PER_WINDOW: Final = 3  # each one opens every receipt: heavy, and rarely wanted twice
QUESTIONS_PER_DAY: Final = 30  # sign-in plan Q15: well above a person's use, far below a script's


class LimitSettings(BaseSettings):
    """The question limits, which a benchmark lifts (`AVA_QUESTIONS_PER_WINDOW`,
    `AVA_QUESTIONS_PER_DAY`): it asks each synthetic person far more questions and
    measures speed, not these walls."""

    model_config = SettingsConfigDict(env_prefix="AVA_", env_file=".env", extra="ignore")

    questions_per_window: int = QUESTIONS_PER_WINDOW
    questions_per_day: int = QUESTIONS_PER_DAY


class PersonLimits:
    def __init__(
        self,
        questions: int = QUESTIONS_PER_WINDOW,
        entries: int = ENTRIES_PER_WINDOW,
        exports: int = EXPORTS_PER_WINDOW,
        questions_per_day: int = QUESTIONS_PER_DAY,
    ) -> None:
        self._questions_per_day = questions_per_day
        self._questions = RateLimitItemPerMinute(questions, WINDOW_MINUTES)
        self._entries = RateLimitItemPerMinute(entries, WINDOW_MINUTES)
        self._exports = RateLimitItemPerMinute(exports, WINDOW_MINUTES)
        self._limiter = MovingWindowRateLimiter(MemoryStorage())

    @property
    def questions_per_day(self) -> int:
        """The daily ceiling, which the plans keep for model answers (D129)."""
        return self._questions_per_day

    async def admit_question(self, user_id: uuid.UUID) -> None:
        await self._admit(self._questions, user_id, "question")

    async def admit_daily_question(
        self, connection: AsyncConnection, user_id: uuid.UUID, now: datetime
    ) -> None:
        """Refuses past today's questions, counted in Postgres so a restart can't reset it."""
        asked = await questions_asked_today(connection, user_id, now)
        if asked >= self._questions_per_day:
            raise RefusedError(RefusalReason.DAILY_LIMIT)

    async def admit_entry(self, user_id: uuid.UUID) -> None:
        await self._admit(self._entries, user_id, "entry")

    async def admit_export(self, user_id: uuid.UUID) -> None:
        await self._admit(self._exports, user_id, "export")

    async def _admit(self, limit: RateLimitItem, user_id: uuid.UUID, kind: str) -> None:
        if not self._limiter.hit(limit, str(user_id), kind):
            raise RefusedError(RefusalReason.RATE_LIMITED)


async def local_midnight(
    connection: AsyncConnection, user_id: uuid.UUID, now: datetime
) -> datetime:
    """The start of the person's own day (D43), where a daily count begins."""
    zone_name = await connection.scalar(select(users.c.time_zone).where(users.c.user_id == user_id))
    zone = ZoneInfo(zone_name or DEFAULT_TIME_ZONE)
    return datetime.combine(now.astimezone(zone).date(), time(0), zone)


async def questions_asked_today(
    connection: AsyncConnection, user_id: uuid.UUID, now: datetime
) -> int:
    """Questions the person asked since their own local midnight (D43), refusals and small
    talk left out. A fixed refusal still counts: it is judged, so it costs (D112)."""
    midnight = await local_midnight(connection, user_id, now)
    asked = await connection.scalar(
        select(func.count()).where(
            requests.c.user_id == user_id,
            requests.c.kind == RequestKind.ASK,
            requests.c.status != RequestStatus.REFUSED,
            requests.c.started_at >= midnight,
            ~_is_small_talk(),
        )
    )
    return asked or 0


def _is_small_talk() -> Exists:
    """The router sent the question to small talk (request_routes, since migration 0070)."""
    return exists().where(
        request_routes.c.request_id == requests.c.request_id,
        request_routes.c.route.in_(SMALL_TALK_ROUTES),
    )


class HourlyLimit:
    """At most `per_hour` of one kind of request per person in any hour, in memory like the
    limits above."""

    def __init__(self, per_hour: int, kind: str) -> None:
        self._limit = RateLimitItemPerHour(per_hour)
        self._kind = kind
        self._limiter = MovingWindowRateLimiter(MemoryStorage())

    def admit(self, user_id: uuid.UUID) -> bool:
        return self._limiter.hit(self._limit, str(user_id), self._kind)
