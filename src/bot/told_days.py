"""Tells Yosan that a frozen reply naming the deletion day reached the person (D160, bug 269).

Someone's account may only be deleted once they knew the day for a week, so the day counts from
the moment a reply naming it was sent, not when it was written. In both chats:
1. `watching_replies()` opens a list for one incoming message;
2. `Frozen.line` (frozen.py) adds each line it writes that names a day, wherever in the bot;
3. each text that went is handed to `tell_sent`, which reports the days it holds.

The list lives for one message only (a ContextVar), so no reply can be reported for anybody
else. Whatever goes wrong, the day isn't reported: the account then stays longer, never less.
"""

import logging
from collections.abc import Awaitable, Callable, Generator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from typing import Final

import httpx
from aiogram import Bot, Dispatcher
from aiogram.client.session.middlewares.base import BaseRequestMiddleware, NextRequestMiddlewareType
from aiogram.methods import EditMessageText, Response, SendMessage, TelegramMethod
from aiogram.methods.base import TelegramType
from aiogram.types import TelegramObject

from ava_client import AvaClient
from ava_client.deletion_day import NamedDayJson, tell_deletion_day

log: Final = logging.getLogger("bot.told_days")

# aiogram's middleware handler. aiogram types the context dict as dict[str, Any]; its values
# are only passed on here.
type Handler = Callable[[TelegramObject, dict[str, object]], Awaitable[object]]


@dataclass(frozen=True)
class WrittenDay:
    """A line that names someone's deletion day, not sent yet."""

    line: str
    named: NamedDayJson


# None: no message is being handled, so nothing is noted (a reminder loop, a test).
_written: ContextVar[list[WrittenDay] | None] = ContextVar("written_deletion_days", default=None)


@contextmanager
def watching_replies() -> Generator[None]:
    """Around handling one message, its replies' sending included."""
    token = _written.set([])
    try:
        yield
    finally:
        _written.reset(token)


def note_written(line: str, named: NamedDayJson) -> None:
    written = _written.get()
    if written is not None:
        written.append(WrittenDay(line, named))


async def tell_sent(client: AvaClient, text: str) -> None:
    """`text` was sent: reports each day it names, once. Never raises, as the reply went."""
    written = _written.get()
    if not written:
        return
    arrived = [each for each in written if each.line in text]
    written[:] = [each for each in written if each not in arrived]
    for named in {each.named["user_id"]: each.named for each in arrived}.values():
        try:
            await tell_deletion_day(client, named)
        except httpx.HTTPError as error:
            log.error("deletion_day_not_told error_type=%s", type(error).__name__)


class TellSentDays(BaseRequestMiddleware):
    """Telegram's side of `tell_sent`: every message the bot sends or edits passes here."""

    def __init__(self, client: AvaClient) -> None:
        self._client = client

    async def __call__(
        self,
        make_request: NextRequestMiddlewareType[TelegramType],
        bot: Bot,
        method: TelegramMethod[TelegramType],
    ) -> Response[TelegramType]:
        answer = await make_request(bot, method)
        text = _text_of(method)
        if text is not None:
            await tell_sent(self._client, text)
        return answer


def _text_of(method: TelegramMethod[TelegramType]) -> str | None:
    """None: it shows no message text. (Apart, so the check doesn't narrow `method`.)"""
    return method.text if isinstance(method, SendMessage | EditMessageText) else None


async def _watched(handler: Handler, event: TelegramObject, data: dict[str, object]) -> object:
    with watching_replies():
        return await handler(event, data)


def watch_updates(dispatcher: Dispatcher) -> None:
    dispatcher.update.outer_middleware(_watched)
