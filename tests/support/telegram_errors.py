"""Telegram's errors as aiogram raises them, for the once-a-minute loops' tests: a chat gone for
good, Telegram asking the bot to slow down, a network drop for one send, and Telegram
refusing the bot itself (its token revoked)."""

from aiogram.exceptions import (
    TelegramBadRequest,
    TelegramNetworkError,
    TelegramRetryAfter,
    TelegramUnauthorizedError,
)
from aiogram.methods import SendMessage


def chat_not_found(chat_id: int) -> TelegramBadRequest:
    method = SendMessage(chat_id=chat_id, text="")
    return TelegramBadRequest(method=method, message="Bad Request: chat not found")


def too_many_requests(chat_id: int) -> TelegramRetryAfter:
    method = SendMessage(chat_id=chat_id, text="")
    return TelegramRetryAfter(method=method, message="Too Many Requests", retry_after=5)


def network_drop(chat_id: int) -> TelegramNetworkError:
    method = SendMessage(chat_id=chat_id, text="")
    return TelegramNetworkError(method=method, message="HTTP Client says - ClientConnectorError")


def token_revoked(chat_id: int) -> TelegramUnauthorizedError:
    method = SendMessage(chat_id=chat_id, text="")
    return TelegramUnauthorizedError(method=method, message="Unauthorized")
