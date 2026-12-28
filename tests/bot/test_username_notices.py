"""Telegram's username question (bot/username_notices.py, D144): it asks in the person's
language with a button for the suggestion; a chat gone for good is marked asked, a busy
Telegram stops the round, and a bulk round waits between sends. Yosan and Telegram are
faked."""

import uuid

import pytest
from aiogram.types import InlineKeyboardMarkup

import bot.username_notices as username_notices
from ava_client.username_notices import TelegramUsernameNoticeResponse
from bot.button_data import UseUsername
from bot.tell_terms import SECONDS_BETWEEN_SENDS
from bot.username_lines import USERNAME_LINES

from ..support.telegram_errors import (
    chat_not_found,
    network_drop,
    token_revoked,
    too_many_requests,
)

FIRST_CHAT, SECOND_CHAT = 1, 2


def _owed(
    telegram_user_id: int, language: str | None, is_reminder: bool
) -> TelegramUsernameNoticeResponse:
    return {
        "user_id": str(uuid.uuid4()),
        "telegram_user_id": telegram_user_id,
        "language": language,
        "suggestion": f"citra{telegram_user_id}",
        "is_reminder": is_reminder,
    }


ASKED: list[str] = []  # whom the fake Yosan was told were asked


class FakeYosan:
    # The first is asked for the first time, the second a week after.
    owed = (_owed(FIRST_CHAT, "id", False), _owed(SECOND_CHAT, "ja", True))

    def __init__(self, _client: object) -> None:
        pass

    async def due_on_telegram(self) -> list[TelegramUsernameNoticeResponse]:
        return list(self.owed)

    async def asked(self, user_id: str) -> None:
        ASKED.append(user_id)


class Telegram:
    """Telegram, failing the first chat with `error` when there is one."""

    def __init__(self, error: Exception | None = None) -> None:
        self.error = error
        self.sent: list[tuple[int, str, InlineKeyboardMarkup]] = []
        self.parse_modes: list[str | None] = []

    async def send_message(
        self,
        chat_id: int,
        text: str,
        *,
        parse_mode: str | None,
        reply_markup: InlineKeyboardMarkup,
    ) -> None:
        if self.error is not None and chat_id == FIRST_CHAT:
            raise self.error
        self.parse_modes.append(parse_mode)
        self.sent.append((chat_id, text, reply_markup))


WAITS: list[float] = []


async def _no_wait(seconds: float) -> None:
    WAITS.append(seconds)


@pytest.fixture(autouse=True)
def fake_yosan(monkeypatch: pytest.MonkeyPatch) -> None:
    ASKED.clear()
    WAITS.clear()
    monkeypatch.setattr(username_notices, "UsernameNotices", FakeYosan)


async def test_each_is_asked_in_their_language_first_with_the_notice_then_the_reminder() -> None:
    telegram = Telegram()
    # The fakes stand in for aiogram's Bot and the AvaClient, which the loop only calls.
    await username_notices.send_username_notices(telegram, object(), _no_wait)  # type: ignore[arg-type]
    (_, id_text, id_markup), (_, ja_text, _) = telegram.sent
    assert id_text == USERNAME_LINES["id"].notice.format(suggestion="citra1")
    assert ja_text == USERNAME_LINES["ja"].reminder.format(suggestion="citra2")
    button = id_markup.inline_keyboard[0][0]
    assert (button.text, button.callback_data) == (
        "Pakai citra1",
        UseUsername(name="citra1").pack(),
    )
    assert ASKED == [owed["user_id"] for owed in FakeYosan.owed]
    assert telegram.parse_modes == [None, None]  # plain text: a name is never read as HTML


async def test_a_chat_gone_for_good_is_marked_asked_and_the_next_still_hears() -> None:
    telegram = Telegram(chat_not_found(FIRST_CHAT))
    # As above: fakes for the Bot and the client.
    delivered = await username_notices.send_username_notices(telegram, object(), _no_wait)  # type: ignore[arg-type]
    assert (delivered, [chat for chat, _, _ in telegram.sent]) == (1, [SECOND_CHAT])
    assert len(ASKED) == 2


@pytest.mark.parametrize("error", [too_many_requests(FIRST_CHAT), token_revoked(FIRST_CHAT)])
async def test_slow_down_or_a_refused_bot_ends_the_round_and_leaves_all_owed(
    error: Exception,
) -> None:
    telegram = Telegram(error)
    # As above: fakes for the Bot and the client.
    await username_notices.send_username_notices(telegram, object(), _no_wait)  # type: ignore[arg-type]
    assert (telegram.sent, ASKED) == ([], [])


async def test_a_network_drop_leaves_that_one_owed_and_the_next_still_hears() -> None:
    telegram = Telegram(network_drop(FIRST_CHAT))
    # As above: fakes for the Bot and the client.
    await username_notices.send_username_notices(telegram, object(), _no_wait)  # type: ignore[arg-type]
    assert [chat for chat, _, _ in telegram.sent] == [SECOND_CHAT]
    assert ASKED == [FakeYosan.owed[1]["user_id"]]


async def test_a_bulk_round_waits_between_sends() -> None:
    # As above: fakes for the Bot and the client.
    await username_notices.send_username_notices(Telegram(), object(), _no_wait)  # type: ignore[arg-type]
    assert WAITS == [SECONDS_BETWEEN_SENDS]
