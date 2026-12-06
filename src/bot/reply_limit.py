"""The bot's cap on replies (D38, rule 12): at most 20 messages a minute, everyone together.

A burst of sends is what gets a bot limited by Telegram, and a runaway loop shouldn't be
able to cause one. Only new messages count; edits that stream an answer into its message
don't, or one long answer would use up the minute. Past the cap a reply waits for room
rather than being dropped: a lost confirmation is worse than a late one.

Plain code over a library: a window of send times, with the clock and the sleep passed in
so tests don't wait.
"""

import asyncio
import time
from collections import deque
from collections.abc import Awaitable, Callable
from typing import Any, Final

from aiogram import Bot
from aiogram.client.session.middlewares.base import BaseRequestMiddleware, NextRequestMiddlewareType
from aiogram.methods import SendDocument, SendMessage, SendPhoto, TelegramMethod

REPLIES_PER_MINUTE: Final = 20
WINDOW_SECONDS: Final = 60.0
NEW_MESSAGES = (SendMessage, SendPhoto, SendDocument)


class ReplyLimit(BaseRequestMiddleware):
    def __init__(
        self,
        per_minute: int = REPLIES_PER_MINUTE,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    ) -> None:
        self._per_minute = per_minute
        self._clock = clock
        self._sleep = sleep
        self._sent: deque[float] = deque()
        self._lock = asyncio.Lock()

    async def __call__(
        self,
        make_request: NextRequestMiddlewareType[Any],
        bot: Bot,
        method: TelegramMethod[Any],
    ) -> Any:
        if isinstance(method, NEW_MESSAGES):
            await self._wait_for_room()
        return await make_request(bot, method)

    async def _wait_for_room(self) -> None:
        async with self._lock:
            now = self._clock()
            while self._sent and now - self._sent[0] >= WINDOW_SECONDS:
                self._sent.popleft()
            if len(self._sent) >= self._per_minute:
                await self._sleep(WINDOW_SECONDS - (now - self._sent[0]))
                self._sent.popleft()
            self._sent.append(self._clock())
