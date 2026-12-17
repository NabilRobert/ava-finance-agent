"""The bot's lost-sheet messages (A6a) when Telegram fails for one person: everyone else is
still told, a chat gone for good isn't tried again, and a busy Telegram is tried next
minute. Yosan and Telegram are faked; the whole loop is scripted in tests/test_bot_sheet.py."""

import uuid
from datetime import UTC, datetime

import pytest
from aiogram.exceptions import TelegramBadRequest, TelegramRetryAfter
from aiogram.methods import SendMessage

import bot.sheet_notices as sheet_notices

FIRST_CHAT, SECOND_CHAT = 1, 2


def _loss(telegram_user_id: int) -> dict[str, object]:
    return {
        "user_id": str(uuid.uuid4()),
        "telegram_user_id": telegram_user_id,
        "language": "en",
        "lost_reason": "not_found",
        "lost_at": datetime.now(UTC).isoformat(),
    }


TOLD: list[str] = []  # whose losses the fake Yosan was told about


class FakeYosan:
    """Two losses not told yet."""

    losses = (_loss(FIRST_CHAT), _loss(SECOND_CHAT))

    def __init__(self, _client: object) -> None:
        pass

    async def lost(self) -> list[dict[str, object]]:
        return list(self.losses)

    async def told(self, user_id: str, _lost_at: str) -> None:
        TOLD.append(user_id)


class FailingFirstChat:
    """Telegram, failing the first chat with `error`."""

    def __init__(self, error: Exception) -> None:
        self.error = error
        self.sent: list[int] = []

    async def send_message(self, chat_id: int, _text: str, **_: object) -> None:
        if chat_id == FIRST_CHAT:
            raise self.error
        self.sent.append(chat_id)


def _bad_request() -> TelegramBadRequest:
    method = SendMessage(chat_id=FIRST_CHAT, text="")
    return TelegramBadRequest(method=method, message="Bad Request: chat not found")


def _busy() -> TelegramRetryAfter:
    method = SendMessage(chat_id=FIRST_CHAT, text="")
    return TelegramRetryAfter(method=method, message="Too Many Requests", retry_after=5)


@pytest.fixture(autouse=True)
def fake_yosan(monkeypatch: pytest.MonkeyPatch) -> None:
    TOLD.clear()
    monkeypatch.setattr(sheet_notices, "Sheet", FakeYosan)


async def test_a_chat_gone_for_good_is_marked_told_and_the_next_person_still_hears() -> None:
    telegram = FailingFirstChat(_bad_request())
    delivered = await sheet_notices.send_lost_notices(telegram, object())  # type: ignore[arg-type]
    assert (delivered, telegram.sent) == (1, [SECOND_CHAT])
    assert TOLD == [str(loss["user_id"]) for loss in FakeYosan.losses]


async def test_a_busy_telegram_leaves_the_loss_for_next_minute_and_goes_on() -> None:
    telegram = FailingFirstChat(_busy())
    await sheet_notices.send_lost_notices(telegram, object())  # type: ignore[arg-type]
    assert telegram.sent == [SECOND_CHAT]
    assert TOLD == [str(FakeYosan.losses[1]["user_id"])]
