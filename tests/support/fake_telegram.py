"""A stand-in for Telegram's Bot API: records what the bot sends, answers like Telegram would.

No network: the bot's session is replaced, and updates are fed straight to
the dispatcher, the way aiogram's own tests drive bots. A conversation reads
as `say`, `send_photo` and `tap`, and `replies` is what the person saw.
"""

import io
from collections.abc import AsyncGenerator
from datetime import UTC, datetime
from typing import cast

from aiogram import Bot, Dispatcher
from aiogram.client.session.base import BaseSession
from aiogram.methods import EditMessageText, GetFile, SendMessage, TelegramMethod
from aiogram.methods.base import TelegramType
from aiogram.types import (
    CallbackQuery,
    Chat,
    Document,
    File,
    InlineKeyboardMarkup,
    Message,
    PhotoSize,
    Update,
    User,
)
from PIL import Image
from pydantic import BaseModel

BOT_USER = User(id=1, is_bot=True, first_name="Ava")
FAKE_TOKEN = "42:TEST"  # the shape aiogram checks; no request leaves the process


def jpeg_bytes() -> bytes:
    output = io.BytesIO()
    Image.new("RGB", (800, 600), "white").save(output, format="JPEG")
    return output.getvalue()


class FakeSession(BaseSession):
    def __init__(self) -> None:
        super().__init__()
        # Each method's result type differs, so they are kept as the pydantic models they are.
        self.sent: list[BaseModel] = []
        self.files: dict[str, bytes] = {}  # by file id; any other is the same white photo
        self._next_message_id = 100

    async def make_request(
        self, bot: Bot, method: TelegramMethod[TelegramType], timeout: int | None = None
    ) -> TelegramType:
        self.sent.append(method)
        answer: object = True
        if isinstance(method, SendMessage | EditMessageText):
            self._next_message_id += 1
            chat_id = int(getattr(method, "chat_id", None) or 0)
            answer = Message(
                message_id=self._next_message_id,
                date=datetime.now(UTC),
                chat=Chat(id=chat_id, type="private"),
                from_user=BOT_USER,
                text=method.text,
            ).as_(bot)  # bound, as the real session binds what Telegram returns
        elif isinstance(method, GetFile):
            path = f"photos/{method.file_id}"
            answer = File(file_id=method.file_id, file_unique_id="u", file_path=path)
        # aiogram types the answer by the method sent (TelegramType); pyright cannot tie the
        # answer built here for one method to that method's type.
        return cast(TelegramType, answer)

    async def stream_content(
        self,
        url: str,
        headers: dict[str, object] | None = None,
        timeout: int = 30,
        chunk_size: int = 65536,
        raise_for_status: bool = True,
    ) -> AsyncGenerator[bytes]:
        yield self.files.get(url.rsplit("/", 1)[-1]) or jpeg_bytes()

    async def close(self) -> None:
        return None


class Person:
    """One Telegram user talking to the bot."""

    def __init__(self, dispatcher: Dispatcher, bot: Bot, telegram_id: int, name: str) -> None:
        self.dispatcher, self.bot = dispatcher, bot
        self.user = User(id=telegram_id, is_bot=False, first_name=name, username=name.lower())
        self.chat = Chat(id=telegram_id, type="private")
        self._update_id = 0

    def _message(
        self,
        text: str | None = None,
        photo: list[PhotoSize] | None = None,
        caption: str | None = None,
        album: str | None = None,
        document: Document | None = None,
    ) -> Message:
        self._update_id += 1
        return Message(
            message_id=self._update_id,
            date=datetime.now(UTC),
            chat=self.chat,
            from_user=self.user,
            text=text,
            photo=photo,
            caption=caption,
            media_group_id=album,
            document=document,
        )

    async def _feed(
        self, message: Message | None = None, callback_query: CallbackQuery | None = None
    ) -> None:
        self._update_id += 1
        update = Update(update_id=self._update_id, message=message, callback_query=callback_query)
        await self.dispatcher.feed_update(self.bot, update)

    async def say(self, text: str) -> None:
        await self._feed(message=self._message(text=text))

    async def send_photo(
        self, caption: str | None, file_id: str = "photo-1", album: str | None = None
    ) -> None:
        """`album`: the photos sent together share one, and come as a message each."""
        photo = [PhotoSize(file_id=file_id, file_unique_id="p1", width=800, height=600)]
        await self._feed(message=self._message(photo=photo, caption=caption, album=album))

    async def send_file(
        self, mime_type: str, caption: str | None = None, file_size: int = 1000
    ) -> None:
        document = Document(
            file_id="file-1", file_unique_id="f1", mime_type=mime_type, file_size=file_size
        )
        await self._feed(message=self._message(caption=caption, document=document))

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
