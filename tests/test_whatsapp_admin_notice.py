"""The admin hears of a newcomer who joined through WhatsApp, with Block (D86, D23)."""

import logging

import pytest
from aiogram.methods import SendMessage
from aiogram.types import InlineKeyboardMarkup

from ava.metadata.vocabulary import ApprovalStatus
from bot.decisions import block_button
from tests.conftest import Databases
from tests.fake_telegram import FAKE_TOKEN, FakeSession
from tests.whatsapp_fixtures import new_lid
from tests.whatsapp_people import add_email, ready_person, set_status
from tests.whatsapp_talk import talk
from whatsapp.admin_notice import LoggedNewcomerNotice, TelegramNewcomerNotice

ADMIN_ID = 777
USER_ID = "8b1d6a52-0000-4000-8000-000000000001"


async def test_the_notice_names_the_masked_account_and_offers_block() -> None:
    session = FakeSession()
    await TelegramNewcomerNotice(FAKE_TOKEN, ADMIN_ID, session).tell(USER_ID, "r***@gmail.com")
    [sent] = session.sent
    assert isinstance(sent, SendMessage)
    assert sent.chat_id == ADMIN_ID
    assert "WhatsApp" in sent.text and "r***@gmail.com" in sent.text and USER_ID in sent.text
    assert isinstance(sent.reply_markup, InlineKeyboardMarkup)
    assert sent.reply_markup == block_button(USER_ID)


async def test_without_a_token_the_newcomer_is_only_logged(
    caplog: pytest.LogCaptureFixture,
) -> None:
    with caplog.at_level(logging.INFO):
        await LoggedNewcomerNotice().tell(USER_ID, "r***@gmail.com")
    assert USER_ID in caplog.text


async def test_a_web_sign_ups_ya_tells_the_admin(databases: Databases) -> None:
    user_id = await ready_person(databases.app, telegram_user_id=None, username=None)
    await set_status(databases.app, user_id, ApprovalStatus.PENDING)
    await add_email(databases.app, user_id, "rina.putri@gmail.com")
    lid = new_lid()
    async with talk(databases.app) as chat:
        await chat.say(lid, f"HUBUNGKAN {await chat.new_code(user_id)}")
        await chat.say(lid, "ya")
    assert chat.newcomers.told == [(str(user_id), "r***@gmail.com")]


async def test_reconnecting_tells_the_admin_nothing(databases: Databases) -> None:
    user_id, lid = await ready_person(databases.app), new_lid()
    async with talk(databases.app) as chat:
        await chat.say(lid, f"HUBUNGKAN {await chat.new_code(user_id)}")
        await chat.say(lid, "ya")
    assert chat.newcomers.told == []
