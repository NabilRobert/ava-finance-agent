"""Telegram's errors as aiogram raises them, for the once-a-minute loops' tests: a chat gone for
good, and Telegram asking the bot to slow down."""

from aiogram.exceptions import TelegramBadRequest, TelegramRetryAfter
from aiogram.methods import SendMessage


def chat_not_found(chat_id: int) -> TelegramBadRequest:
    method = SendMessage(chat_id=chat_id, text="")
    return TelegramBadRequest(method=method, message="Bad Request: chat not found")


def too_many_requests(chat_id: int) -> TelegramRetryAfter:
    method = SendMessage(chat_id=chat_id, text="")
    return TelegramRetryAfter(method=method, message="Too Many Requests", retry_after=5)
