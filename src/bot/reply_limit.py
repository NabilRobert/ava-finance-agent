"""The bot's cap on replies (D67, amending D38's rule 12): Telegram's own limits, per chat
and in total, instead of one shared line.

Telegram allows about 1 message a second in one chat and about 30 a second across all
chats (Bot API FAQ). The bot sends at most 1 a second in any one chat, which also stops a
runaway loop aimed at one person, and at most 25 a second in total, a margin under 30.
The old cap, 20 a minute for everyone together, came from the WhatsApp-based tracker,
where bursts get numbers banned; on Telegram it made the 200th person in a busy minute
wait about 9 minutes.

Only new messages count; edits that stream an answer into its message don't, or one long
answer would use up the second. Past a cap a reply waits for room rather than being
dropped: a lost confirmation is worse than a late one. A chat waits under its own lock,
so a chat at its limit never holds up anyone else; the shared count is only touched
briefly. If Telegram still says to slow down (429 with retry_after), the reply waits that
long and is sent once more.

Plain code over a library: two windows of send times, with the clock and the sleep passed
in so tests don't wait.
"""

import asyncio
import time
from collections import deque
from collections.abc import Awaitable, Callable
from typing import Final

from aiogram import Bot
from aiogram.client.session.middlewares.base import BaseRequestMiddleware, NextRequestMiddlewareType
from aiogram.exceptions import TelegramRetryAfter
from aiogram.methods import Response, SendDocument, SendMessage, SendPhoto, TelegramMethod
from aiogram.methods.base import TelegramType

REPLIES_PER_SECOND: Final = 25  # Telegram allows about 30 across all chats
REPLIES_PER_CHAT_SECOND: Final = 1  # Telegram allows about 1 in one chat
WINDOW_SECONDS: Final = 1.0
MAX_TRACKED_CHATS: Final = 10_000  # past this, chats idle for a window are forgotten
NEW_MESSAGES = (SendMessage, SendPhoto, SendDocument)

type Clock = Callable[[], float]
type Sleep = Callable[[float], Awaitable[None]]


def _as_new_message(
    method: TelegramMethod[TelegramType],
) -> SendMessage | SendPhoto | SendDocument | None:
    """The request as a new message; None for any other (an edit, a callback answer).

    A function of its own so the isinstance check doesn't narrow the caller's `method`,
    which make_request needs with its own Telegram result type."""
    return method if isinstance(method, NEW_MESSAGES) else None


class ReplyLimit(BaseRequestMiddleware):
    def __init__(
        self,
        per_second: int = REPLIES_PER_SECOND,
        per_chat_second: int = REPLIES_PER_CHAT_SECOND,
        clock: Clock = time.monotonic,
        sleep: Sleep = asyncio.sleep,
    ) -> None:
        self._per_second = per_second
        self._per_chat_second = per_chat_second
        self._clock = clock
        self._sleep = sleep
        self._sent: deque[float] = deque()  # everyone's sends in the last window
        self._lock = asyncio.Lock()  # held only to read or add to `_sent`, never to sleep
        self._sent_in_chat: dict[object, deque[float]] = {}
        self._chat_locks: dict[object, asyncio.Lock] = {}

    async def __call__(
        self,
        make_request: NextRequestMiddlewareType[TelegramType],
        bot: Bot,
        method: TelegramMethod[TelegramType],
    ) -> Response[TelegramType]:
        new_message = _as_new_message(method)
        if new_message is None:
            return await make_request(bot, method)
        await self._wait_for_room(new_message.chat_id)
        try:
            return await make_request(bot, method)
        except TelegramRetryAfter as slow_down:
            await self._sleep(float(slow_down.retry_after))
            return await make_request(bot, method)

    async def _wait_for_room(self, chat_id: object) -> None:
        async with self._chat_lock(chat_id):
            in_chat = self._sent_in_chat.setdefault(chat_id, deque())
            await self._wait_in_window(in_chat, self._per_chat_second)
            await self._wait_for_everyone()
            in_chat.append(self._clock())

    async def _wait_for_everyone(self) -> None:
        while True:
            async with self._lock:
                wait = self._wait_needed(self._sent, self._per_second)
                if wait == 0:
                    self._sent.append(self._clock())
                    return
            await self._sleep(wait)

    async def _wait_in_window(self, sends: deque[float], limit: int) -> None:
        wait = self._wait_needed(sends, limit)
        if wait:
            await self._sleep(wait)
            self._wait_needed(sends, limit)  # drops the send that has now left the window

    def _wait_needed(self, sends: deque[float], limit: int) -> float:
        """How long until the window has room: 0 when it has room now."""
        now = self._clock()
        while sends and now - sends[0] >= WINDOW_SECONDS:
            sends.popleft()
        if len(sends) < limit:
            return 0.0
        return WINDOW_SECONDS - (now - sends[0])

    def _chat_lock(self, chat_id: object) -> asyncio.Lock:
        if len(self._chat_locks) > MAX_TRACKED_CHATS:
            self._forget_idle_chats()
        return self._chat_locks.setdefault(chat_id, asyncio.Lock())

    def _forget_idle_chats(self) -> None:
        now = self._clock()
        for chat_id, sends in list(self._sent_in_chat.items()):
            lock = self._chat_locks.get(chat_id)
            is_idle = not sends or now - sends[-1] >= WINDOW_SECONDS
            if is_idle and (lock is None or not lock.locked()):
                del self._sent_in_chat[chat_id]
                self._chat_locks.pop(chat_id, None)
