"""The admin hears of a newcomer who signed up in the WhatsApp chat, with Block (D89, D23)."""

import logging

import pytest
from aiogram import Bot
from aiogram.exceptions import TelegramServerError
from aiogram.methods import SendMessage, TelegramMethod
from aiogram.methods.base import TelegramType

from bot.decisions import block_button
from pipeline.settings import Settings
from tests.fake_telegram import FAKE_TOKEN, FakeSession
from whatsapp.admin_notice import (
    LoggedNewcomerNotice,
    TelegramNewcomerNotice,
    newcomer_notice_from,
)

ADMIN_ID = 777
USER_ID = "8b1d6a52-0000-4000-8000-000000000001"


class DownSession(FakeSession):
    """Telegram answering 500 to everything."""

    async def make_request(
        self,
        bot: Bot,  # noqa: ARG002 (BaseSession's shape)
        method: TelegramMethod[TelegramType],
        timeout: int | None = None,  # noqa: ARG002 (BaseSession's shape)
    ) -> TelegramType:
        raise TelegramServerError(method, "Internal Server Error")


async def test_the_notice_names_the_yosan_id_and_offers_block() -> None:
    session = FakeSession()
    await TelegramNewcomerNotice(FAKE_TOKEN, ADMIN_ID, session).tell(USER_ID)
    [sent] = session.sent
    assert isinstance(sent, SendMessage)
    assert sent.chat_id == ADMIN_ID
    assert "WhatsApp" in sent.text and USER_ID in sent.text
    assert sent.reply_markup == block_button(USER_ID)


async def test_a_telegram_that_fails_never_stops_the_sign_up(
    caplog: pytest.LogCaptureFixture,
) -> None:
    session = DownSession()
    with caplog.at_level(logging.WARNING):
        await TelegramNewcomerNotice(FAKE_TOKEN, ADMIN_ID, session).tell(USER_ID)
    assert "whatsapp_newcomer_notice_failed" in caplog.text


async def test_without_a_token_the_newcomer_is_only_logged(
    caplog: pytest.LogCaptureFixture,
) -> None:
    with caplog.at_level(logging.INFO):
        await LoggedNewcomerNotice().tell(USER_ID)
    assert USER_ID in caplog.text


def test_a_token_that_isnt_shaped_like_one_falls_back_to_the_log() -> None:
    """aiogram refuses it before any send, which would cost the newcomer their welcome
    (bug 72), so it is caught once, at the start."""
    malformed = "not-a-token"
    settings = Settings(telegram_bot_token=malformed, admin_telegram_id=ADMIN_ID)
    assert isinstance(newcomer_notice_from(settings), LoggedNewcomerNotice)


def test_a_good_token_and_admin_id_send_through_telegram() -> None:
    settings = Settings(telegram_bot_token=FAKE_TOKEN, admin_telegram_id=ADMIN_ID)
    assert isinstance(newcomer_notice_from(settings), TelegramNewcomerNotice)
