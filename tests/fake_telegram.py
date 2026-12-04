"""A stand-in for Telegram's Bot API: records what the bot sends, answers like Telegram would.

No network: the bot's session is replaced, and updates are fed straight to
the dispatcher, the way aiogram's own tests drive bots. A conversation reads
as `say`, `send_photo` and `tap`, and `replies` is what the person saw.
"""

import io
from collections.abc import AsyncGenerator
from datetime import UTC, datetime
from typing import Any

from aiogram import Bot, Dispatcher
from aiogram.client.session.base import BaseSession
from aiogram.methods import EditMessageText, GetFile, SendMessage, TelegramMethod
from aiogram.types import (
    CallbackQuery,
    Chat,
    File,
    InlineKeyboardMarkup,
    Message,
    PhotoSize,
    Update,
    User,
)
from PIL import Image

BOT_USER = User(id=1, is_bot=True, first_name="Ava")
FAKE_TOKEN = "42:TEST"  # the shape aiogram checks; no request leaves the process


def jpeg_bytes() -> bytes:
    output = io.BytesIO()
    Image.new("RGB", (800, 600), "white").save(output, format="JPEG")
    return output.getvalue()


class FakeSession(BaseSession):
    def __init__(self) -> None:
        super().__init__()
        self.sent: list[TelegramMethod[Any]] = []
        self._next_message_id = 100

    async def make_request(
        self, bot: Bot, method: TelegramMethod[Any], timeout: int | None = None
    ) -> Any:
        self.sent.append(method)
        if isinstance(method, SendMessage | EditMessageText):
            self._next_message_id += 1
            chat_id = int(getattr(method, "chat_id", None) or 0)
            return Message(
                message_id=self._next_message_id,
                date=datetime.now(UTC),
                chat=Chat(id=chat_id, type="private"),
                from_user=BOT_USER,
                text=method.text,
            ).as_(bot)  # bound, as the real session binds what Telegram returns
        if isinstance(method, GetFile):
            return File(file_id=method.file_id, file_unique_id="u", file_path="photos/1.jpg")
        return True

    async def stream_content(
        self,
        url: str,
        headers: dict[str, Any] | None = None,
        timeout: int = 30,
        chunk_size: int = 65536,
        raise_for_status: bool = True,
    ) -> AsyncGenerator[bytes]:
        yield jpeg_bytes()

    async def close(self) -> None:
        return None


class Person:
    """One Telegram user talking to the bot."""

    def __init__(self, dispatcher: Dispatcher, bot: Bot, telegram_id: int, name: str) -> None:
        self.dispatcher, self.bot = dispatcher, bot
        self.user = User(id=telegram_id, is_bot=False, first_name=name, username=name.lower())
        self.chat = Chat(id=telegram_id, type="private")
        self._update_id = 0

    def _message(self, **fields: Any) -> Message:
        self._update_id += 1
        return Message(
            message_id=self._update_id,
            date=datetime.now(UTC),
            chat=self.chat,
            from_user=self.user,
            **fields,
        )

    async def _feed(self, **fields: Any) -> None:
        self._update_id += 1
        await self.dispatcher.feed_update(self.bot, Update(update_id=self._update_id, **fields))

    async def say(self, text: str) -> None:
        await self._feed(message=self._message(text=text))

    async def send_photo(self, caption: str | None) -> None:
        photo = [PhotoSize(file_id="photo-1", file_unique_id="p1", width=800, height=600)]
        await self._feed(message=self._message(photo=photo, caption=caption))

    async def tap(self, data: str) -> None:
        shown = Message(
            message_id=1, date=datetime.now(UTC), chat=self.chat, from_user=BOT_USER, text="…"
        ).as_(self.bot)  # bound, as a message Telegram delivered would be
        callback = CallbackQuery(
            id=str(self._update_id),
            from_user=self.user,
            chat_instance="c",
            message=shown,
            data=data,
        )
        await self._feed(callback_query=callback)


def texts_to(session: FakeSession, chat_id: int) -> list[str]:
    """Every text the bot sent or edited in one chat, in order."""
    return [
        str(method.text)
        for method in session.sent
        if isinstance(method, SendMessage | EditMessageText) and method.chat_id == chat_id
    ]


def last_buttons(session: FakeSession) -> list[str]:
    """The callback data of the last message that had buttons."""
    for method in reversed(session.sent):
        markup = getattr(method, "reply_markup", None)
        if isinstance(markup, InlineKeyboardMarkup):
            return [str(button.callback_data) for row in markup.inline_keyboard for button in row]
    return []
