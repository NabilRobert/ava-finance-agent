"""How often one chat may be sent to: a window of recent send times per chat, each chat
waiting under its own lock. Shared by the bot's reply cap (reply_limit.py, D67) and
WhatsApp's reply pace (src/whatsapp/limits.py, D70).

A chat at its limit waits under its own lock, so it never holds up anyone else, and its
replies still go out in the order they were written. The caller waits for its shared,
everyone-together pace inside `turn`, so the send is counted for the chat only once it
has room there too.

Plain code over a library: a deque of send times per chat, with the clock and the sleep
passed in so tests don't wait. It lives in bot/ because WhatsApp already reuses the bot's
limits from here (bot.newcomer_limit), and it imports nothing from aiogram.
"""

import asyncio
from collections import deque
from collections.abc import AsyncGenerator, Awaitable, Callable, Hashable
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from typing import Final

MAX_TRACKED_CHATS: Final = 10_000  # past this, chats idle for a window are forgotten

type Clock = Callable[[], float]
type Sleep = Callable[[float], Awaitable[None]]


@dataclass
class SendWindow:
    """At most `limit` sends in any `seconds`."""

    limit: int
    seconds: float
    sends: deque[float] = field(default_factory=deque[float])

    def wait_needed(self, now: float) -> float:
        """How long until the window has room: 0 when it has room now. Forgets sends that
        have left the window."""
        while self.sends and now - self.sends[0] >= self.seconds:
            self.sends.popleft()
        if len(self.sends) < self.limit:
            return 0.0
        return self.seconds - (now - self.sends[0])

    def is_idle(self, now: float) -> bool:
        return not self.sends or now - self.sends[-1] >= self.seconds


class ChatWindows:
    """One SendWindow per chat, each behind its own lock."""

    def __init__(self, per_chat: int, seconds: float, clock: Clock, sleep: Sleep) -> None:
        self._per_chat = per_chat
        self._seconds = seconds
        self._clock = clock
        self._sleep = sleep
        self._windows: dict[Hashable, SendWindow] = {}
        self._locks: dict[Hashable, asyncio.Lock] = {}

    @asynccontextmanager
    async def turn(self, chat_id: Hashable) -> AsyncGenerator[None]:
        """Waits until this chat may be sent to, holds the chat's turn while the caller
        waits for its shared pace, then counts the send. A turn that ends in an error
        (a cancelled wait) counts nothing."""
        async with self._lock_for(chat_id):
            window = self._windows.setdefault(chat_id, SendWindow(self._per_chat, self._seconds))
            wait = window.wait_needed(self._clock())
            if wait:
                await self._sleep(wait)
                window.wait_needed(self._clock())  # drops the send that has now left the window
            yield
            window.sends.append(self._clock())

    def _lock_for(self, chat_id: Hashable) -> asyncio.Lock:
        if len(self._locks) > MAX_TRACKED_CHATS:
            self._forget_idle_chats()
        return self._locks.setdefault(chat_id, asyncio.Lock())

    def _forget_idle_chats(self) -> None:
        now = self._clock()
        for chat_id, window in list(self._windows.items()):
            lock = self._locks.get(chat_id)
            if window.is_idle(now) and (lock is None or not lock.locked()):
                del self._windows[chat_id]
                self._locks.pop(chat_id, None)
