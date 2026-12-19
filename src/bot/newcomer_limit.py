"""How often the bot answers people it hasn't let in yet (D38, rule 12).

Anyone on Telegram can message the bot, and until the admin approves them each message
gets a reply (the agreement, or "still waiting"). The bot's reply cap (reply_limit.py)
is shared by everyone and waits rather than drops, so one stranger's flood would delay
every approved person's answers. Past these limits the bot stays silent to newcomers
instead: at most 3 replies per person per 10 minutes, and all newcomers together at
most half the cap a second, so approved people always keep the other half.
"""

from dataclasses import dataclass, field
from typing import Final

from limits import RateLimitItemPerMinute, RateLimitItemPerSecond
from limits.storage import MemoryStorage
from limits.strategies import MovingWindowRateLimiter

from bot.reply_limit import REPLIES_PER_SECOND

PER_PERSON: Final = RateLimitItemPerMinute(3, 10)  # 3 replies per 10 minutes
ALL_NEWCOMERS: Final = RateLimitItemPerSecond(REPLIES_PER_SECOND // 2)


def _limiter() -> MovingWindowRateLimiter:
    return MovingWindowRateLimiter(MemoryStorage())


@dataclass
class NewcomerLimit:
    limiter: MovingWindowRateLimiter = field(default_factory=_limiter)

    def may_reply(self, telegram_id: int) -> bool:
        """Counts the reply when it may be sent."""
        if not self.limiter.test(ALL_NEWCOMERS, "all"):
            return False
        if not self.limiter.hit(PER_PERSON, "person", str(telegram_id)):
            return False
        return self.limiter.hit(ALL_NEWCOMERS, "all")
