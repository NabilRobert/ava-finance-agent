"""The bot's lost-sheet messages (A6a) when Telegram fails for one person: everyone else is
still told, a chat gone for good isn't tried again, and a busy Telegram is tried next
minute. Yosan and Telegram are faked; the whole loop is scripted in tests/bot/test_bot_sheet.py."""

import uuid
from datetime import UTC, datetime

import pytest

import bot.sheet_notices as sheet_notices

from ..support.telegram_errors import (
    chat_not_found,
    network_drop,
    token_revoked,
    too_many_requests,
)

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


@pytest.fixture(autouse=True)
def fake_yosan(monkeypatch: pytest.MonkeyPatch) -> None:
    TOLD.clear()
    monkeypatch.setattr(sheet_notices, "Sheet", FakeYosan)


async def test_a_chat_gone_for_good_is_marked_told_and_the_next_person_still_hears() -> None:
    telegram = FailingFirstChat(chat_not_found(FIRST_CHAT))
    delivered = await sheet_notices.send_lost_notices(telegram, object())  # type: ignore[arg-type]
    assert (delivered, telegram.sent) == (1, [SECOND_CHAT])
    assert TOLD == [str(loss["user_id"]) for loss in FakeYosan.losses]


async def test_a_network_drop_leaves_the_loss_for_next_minute_and_goes_on() -> None:
    telegram = FailingFirstChat(network_drop(FIRST_CHAT))
    await sheet_notices.send_lost_notices(telegram, object())  # type: ignore[arg-type]
    assert telegram.sent == [SECOND_CHAT]
    assert TOLD == [str(FakeYosan.losses[1]["user_id"])]


@pytest.mark.parametrize("error", [too_many_requests(FIRST_CHAT), token_revoked(FIRST_CHAT)])
async def test_slow_down_or_a_revoked_token_ends_the_round_marking_nobody(
    error: Exception,
) -> None:
    telegram = FailingFirstChat(error)
    await sheet_notices.send_lost_notices(telegram, object())  # type: ignore[arg-type]
    assert (telegram.sent, TOLD) == ([], [])
