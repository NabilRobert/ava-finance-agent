"""How often the WhatsApp service replies, and how many wrong codes a chat may send (D69, D70).

A burst of sends is what gets a WAHA number banned, so WhatsApp keeps the slow pace the bot
had before D67 moved Telegram to Telegram's own limits:
- every reply, everyone together, waits for room under 20 a minute: a late confirmation
  beats a lost one;
- a chat no account has connected gets at most 3 replies per 10 minutes (the bot's
  NewcomerLimit), and all of them together half the replies, then silence;
- a chat may send 5 wrong connect codes an hour (a code is 6 digits, so guessing one is
  slow), then gets one "too many" reply an hour; those replies count toward the strangers'
  half too, so many numbers sending made-up codes can't crowd out connected people.

Each person's own limits on questions and entries (10 questions per 10 minutes, 30 a day,
30 entries per 10 minutes) are Ava's, so they hold on WhatsApp as on Telegram. Counts live
in memory, so a restart resets them: they stop floods, not count exactly. The `limits`
library keeps the windows, as for the bot's newcomers.
"""

import asyncio
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Final

from limits import RateLimitItemPerHour, RateLimitItemPerMinute
from limits.storage import MemoryStorage
from limits.strategies import MovingWindowRateLimiter

from bot.newcomer_limit import NewcomerLimit

REPLIES_PER_MINUTE: Final = 20  # D38's pace, kept for WhatsApp, where bursts get numbers banned
REPLIES: Final = RateLimitItemPerMinute(REPLIES_PER_MINUTE)
ALL_STRANGERS: Final = RateLimitItemPerMinute(REPLIES_PER_MINUTE // 2)
WRONG_CODES: Final = RateLimitItemPerHour(5)
TOO_MANY_NOTICES: Final = RateLimitItemPerHour(1)
SHORTEST_WAIT_SECONDS: Final = 0.05  # never spin on a window that is just about to open


def _limiter() -> MovingWindowRateLimiter:
    return MovingWindowRateLimiter(MemoryStorage())


def _strangers() -> NewcomerLimit:
    return NewcomerLimit(all_newcomers=ALL_STRANGERS)


@dataclass
class ReplyPace:
    """Every reply, everyone together, waits until it fits under REPLIES."""

    limiter: MovingWindowRateLimiter = field(default_factory=_limiter)
    sleep: Callable[[float], Awaitable[None]] = asyncio.sleep

    async def wait_for_room(self) -> None:
        while not self.limiter.hit(REPLIES, "replies"):
            opens_at = self.limiter.get_window_stats(REPLIES, "replies").reset_time
            await self.sleep(max(opens_at - time.time(), SHORTEST_WAIT_SECONDS))


@dataclass
class ChatLimits:
    replies: ReplyPace = field(default_factory=ReplyPace)
    strangers: NewcomerLimit = field(default_factory=_strangers)
    codes: MovingWindowRateLimiter = field(default_factory=_limiter)

    def may_try_code(self, whatsapp_id: str) -> bool:
        return self.codes.test(WRONG_CODES, "wrong", whatsapp_id)

    def count_wrong_code(self, whatsapp_id: str) -> None:
        self.codes.hit(WRONG_CODES, "wrong", whatsapp_id)

    def may_say_too_many(self, whatsapp_id: str) -> bool:
        """The hour's one "too many" notice. The strangers' room is checked first, so a full
        share doesn't use up the notice without sending it."""
        strangers = self.strangers
        if not strangers.limiter.test(strangers.all_newcomers, "all"):
            return False
        if not self.codes.hit(TOO_MANY_NOTICES, "notice", whatsapp_id):
            return False
        return self.may_answer_a_wrong_code()

    def may_answer_a_wrong_code(self) -> bool:
        """Counts a wrong-code reply toward the strangers' total only: the wrong-code limits
        above already hold each chat, more loosely than NewcomerLimit's 3 per 10 minutes,
        so a person who mistypes a code still hears why."""
        strangers = self.strangers
        return strangers.limiter.hit(strangers.all_newcomers, "all")
