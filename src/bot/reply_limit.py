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
in so tests don't wait. The per-chat windows are chat_window.py's, shared with WhatsApp.
"""

import asyncio
import time
from typing import Final

from aiogram import Bot
from aiogram.client.session.middlewares.base import BaseRequestMiddleware, NextRequestMiddlewareType
from aiogram.exceptions import TelegramRetryAfter
from aiogram.methods import Response, SendDocument, SendMessage, SendPhoto, TelegramMethod
from aiogram.methods.base import TelegramType

from bot.chat_window import ChatWindows, Clock, SendWindow, Sleep

REPLIES_PER_SECOND: Final = 25  # Telegram allows about 30 across all chats
REPLIES_PER_CHAT_SECOND: Final = 1  # Telegram allows about 1 in one chat
WINDOW_SECONDS: Final = 1.0
NEW_MESSAGES = (SendMessage, SendPhoto, SendDocument)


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
        self._clock = clock
        self._sleep = sleep
        self._sent = SendWindow(per_second, WINDOW_SECONDS)  # everyone's sends
        self._lock = asyncio.Lock()  # held only to read or add to `_sent`, never to sleep
        self._chats = ChatWindows(per_chat_second, WINDOW_SECONDS, clock, sleep)

    async def __call__(
        self,
        make_request: NextRequestMiddlewareType[TelegramType],
        bot: Bot,
        method: TelegramMethod[TelegramType],
    ) -> Response[TelegramType]:
        new_message = _as_new_message(method)
        if new_message is None:
            return await make_request(bot, method)
        async with self._chats.turn(new_message.chat_id):
            await self._wait_for_everyone()
        try:
            return await make_request(bot, method)
        except TelegramRetryAfter as slow_down:
            await self._sleep(float(slow_down.retry_after))
            return await make_request(bot, method)

    async def _wait_for_everyone(self) -> None:
        while True:
            async with self._lock:
                wait = self._sent.wait_needed(self._clock())
                if wait == 0:
                    self._sent.sends.append(self._clock())
                    return
            await self._sleep(wait)
