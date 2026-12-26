"""How often the WhatsApp service replies, and how many wrong codes a chat may send (D69, D70).

A burst of sends is what gets a WAHA number banned, so WhatsApp keeps the slow pace the bot
had before D67 moved Telegram to Telegram's own limits:
- every reply, everyone together, waits for room under 20 a minute: a late confirmation
  beats a lost one;
- a chat gets at most 1 reply a second, waiting under its own lock (the bot's per-chat
  window, bot/chat_window.py): one chat's burst is spread out, so a reply to another chat
  meanwhile needn't wait for the minute behind it, and one chat's replies stay in order;
- a chat gets at most half the minute's replies (CHAT_SHARE), as all strangers together do:
  one chat replying once a second would otherwise fill the minute in 20 seconds and leave
  every other chat waiting about 40 (bug hunt 115). It waits for its share before it takes
  a place in the shared minute, so it never holds one while waiting;
- a chat's later replies in a minute never take the minute's last few places
  (KEPT_FOR_FIRST_REPLIES): two chats at their share would fill the minute between them,
  and so would any number of busy chats, leaving everyone else waiting (bug 127). Those
  places are kept for the replies of a chat's first turn in the minute (an answer and its
  warning, say), decided once per turn (is_first_turn), so a new person still hears all of
  it however many chats are busy. Telegram has no such hole: a chat there
  gets 1 reply a second of the 25 everyone shares (D67), so it takes 25 busy chats;
- a chat no account has connected gets at most 3 replies per 10 minutes (the bot's
  NewcomerLimit), and all of them together half the replies, then silence;
- a chat WAHA knows no LID for yet is told to wait and send again at most once in 10
  minutes (NO_LID_NOTICES), and each counts toward the strangers' half: WAHA may never learn
  that LID, so a chat retrying "setuju" can neither loop on replies nor use up the share
  real newcomers need (bug hunt 115);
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
from dataclasses import dataclass, field
from typing import Final

from limits import RateLimitItem, RateLimitItemPerHour, RateLimitItemPerMinute
from limits.storage import MemoryStorage
from limits.strategies import MovingWindowRateLimiter

from bot.chat_window import ChatWindows, Clock, Sleep
from bot.newcomer_limit import NewcomerLimit

REPLIES_PER_MINUTE: Final = 20  # D38's pace, kept for WhatsApp, where bursts get numbers banned
REPLIES: Final = RateLimitItemPerMinute(REPLIES_PER_MINUTE)
REPLIES_PER_CHAT: Final = 1  # in CHAT_WINDOW_SECONDS: as the bot's, a second apart in one chat
CHAT_WINDOW_SECONDS: Final = 1.0
ALL_STRANGERS: Final = RateLimitItemPerMinute(REPLIES_PER_MINUTE // 2)
CHAT_SHARE_PER_MINUTE: Final = REPLIES_PER_MINUTE // 2  # one chat's most, as ALL_STRANGERS
CHAT_SHARE: Final = RateLimitItemPerMinute(CHAT_SHARE_PER_MINUTE)
# A quarter of the minute: busy chats' later replies share the other 15 places between them.
KEPT_FOR_FIRST_REPLIES: Final = REPLIES_PER_MINUTE // 4
WRONG_CODES: Final = RateLimitItemPerHour(5)
TOO_MANY_NOTICES: Final = RateLimitItemPerHour(1)
NO_LID_NOTICES: Final = RateLimitItemPerMinute(1, multiples=10)  # one "wait" per 10 minutes
SHORTEST_WAIT_SECONDS: Final = 0.05  # never spin on a window that is just about to open


def _limiter() -> MovingWindowRateLimiter:
    return MovingWindowRateLimiter(MemoryStorage())


def _strangers() -> NewcomerLimit:
    return NewcomerLimit(all_newcomers=ALL_STRANGERS)


@dataclass
class ReplyPace:
    """Every reply waits until its chat has room, then until it fits under REPLIES."""

    limiter: MovingWindowRateLimiter = field(default_factory=_limiter)
    sleep: Sleep = asyncio.sleep
    clock: Clock = time.monotonic  # the per-chat windows' clock; `limits` keeps its own
    chats: ChatWindows = field(init=False)

    def __post_init__(self) -> None:
        self.chats = ChatWindows(REPLIES_PER_CHAT, CHAT_WINDOW_SECONDS, self.clock, self.sleep)

    def is_first_turn(self, chat_id: str) -> bool:
        """Whether the chat has had no reply this minute: asked once before a turn's replies,
        so all of them, not only the first, may use the places kept for first turns."""
        share = self.limiter.get_window_stats(CHAT_SHARE, "chat", chat_id)
        return share.remaining == CHAT_SHARE_PER_MINUTE

    async def wait_for_room(self, chat_id: str, is_first_turn: bool) -> None:
        """`chat_id` is where the reply goes (the sender's reply_to); `is_first_turn` is what
        is_first_turn said before the turn's first reply."""
        async with self.chats.turn(chat_id):
            await self._wait_for(CHAT_SHARE, ("chat", chat_id))
            kept_free = 0 if is_first_turn else KEPT_FOR_FIRST_REPLIES
            await self._wait_for(REPLIES, ("replies",), kept_free)

    async def _wait_for(
        self, window: RateLimitItem, keys: tuple[str, ...], kept_free: int = 0
    ) -> None:
        """Takes a place in `window`, leaving at least `kept_free` places in it for others."""
        while not self._take_place(window, keys, kept_free):
            opens_at = self.limiter.get_window_stats(window, *keys).reset_time
            await self.sleep(max(opens_at - time.time(), SHORTEST_WAIT_SECONDS))

    def _take_place(self, window: RateLimitItem, keys: tuple[str, ...], kept_free: int) -> bool:
        # No await between the check and the hit, so no other reply takes the place between.
        if self.limiter.get_window_stats(window, *keys).remaining <= kept_free:
            return False
        return self.limiter.hit(window, *keys)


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

    def may_say_wait_for_lid(self, whatsapp_id: str) -> bool:
        """This chat's "wait, then send again", while WAHA has no LID for it: one per 10
        minutes, and only while the strangers' share has room, which it then takes."""
        strangers = self.strangers
        if not strangers.limiter.test(strangers.all_newcomers, "all"):
            return False
        if not self.codes.hit(NO_LID_NOTICES, "no_lid", whatsapp_id):
            return False
        return strangers.limiter.hit(strangers.all_newcomers, "all")

    def may_answer_a_wrong_code(self) -> bool:
        """Counts a wrong-code reply toward the strangers' total only: the wrong-code limits
        above already hold each chat, more loosely than NewcomerLimit's 3 per 10 minutes,
        so a person who mistypes a code still hears why."""
        strangers = self.strangers
        return strangers.limiter.hit(strangers.all_newcomers, "all")
