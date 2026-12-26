"""How often the bot answers people it hasn't let in yet (D38, rule 12).

Anyone on Telegram can message the bot, and until they accept the agreement (D35; people
are let in at once since D78) each message gets a reply (the agreement). The bot's reply
cap (reply_limit.py) is shared by everyone and waits rather than drops, so one stranger's
flood would delay every approved person's answers. Past these limits the bot stays silent
to newcomers instead: at most 3 replies per person per 10 minutes, and all newcomers
together at most half the cap a second, so approved people always keep the other half.
"""

from dataclasses import dataclass, field
from typing import Final

from limits import RateLimitItem, RateLimitItemPerMinute, RateLimitItemPerSecond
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
    all_newcomers: RateLimitItem = ALL_NEWCOMERS  # WhatsApp passes its own slower pace

    def may_reply(self, who: int | str) -> bool:
        """Counts the reply when it may be sent. `who` is a Telegram id or a WhatsApp chat."""
        if not self.limiter.test(self.all_newcomers, "all"):
            return False
        if not self.limiter.hit(PER_PERSON, "person", str(who)):
            return False
        return self.limiter.hit(self.all_newcomers, "all")
