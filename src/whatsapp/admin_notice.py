"""Telling the admin of a newcomer who joined through WhatsApp (D87, D23).

A web sign-up whose first chat is WhatsApp is let in by its "YA", so the admin hears of it
as of a Telegram newcomer: in the admin's Telegram, with the bot's Block button (the bot
answers the tap, whichever process sent the message). It names the account as the connect
question did, masked, and the Yosan id; never the phone number, which the admin never sees.

Without the bot token or the admin's id the notice is only logged, as alerts are
(pipeline/alerts.py). A notice that fails or is slow is logged and dropped: it never stops
the person's connect.
"""

import asyncio
import logging
from dataclasses import dataclass
from typing import Protocol

from aiogram import Bot
from aiogram.client.session.base import BaseSession
from aiogram.exceptions import TelegramAPIError

from bot.decisions import block_button
from pipeline.settings import Settings

NOTICE_TIMEOUT_SECONDS = 10  # the "YA" reply waits for it, so a slow Telegram can't hold it

logger = logging.getLogger(__name__)


def newcomer_text(user_id: str, account: str) -> str:
    """Plain text, as the bot's newcomer notice: the account is masked, nothing more."""
    return (
        "Someone new joined Yosan through WhatsApp.\n"
        f"Account: {account}\n"
        f"Yosan user id: {user_id}\n"
        "Block them below only for abuse: the account shuts and its web sessions end."
    )


class NewcomerNotice(Protocol):
    async def tell(self, user_id: str, account: str) -> None: ...


@dataclass(frozen=True)
class TelegramNewcomerNotice:
    """Sends through Telegram's Bot API; tests pass a fake session, so nothing leaves."""

    token: str
    admin_telegram_id: int
    session: BaseSession | None = None

    async def tell(self, user_id: str, account: str) -> None:
        bot = Bot(self.token, session=self.session) if self.session else Bot(self.token)
        send = bot.send_message(
            self.admin_telegram_id,
            newcomer_text(user_id, account),
            parse_mode=None,
            reply_markup=block_button(user_id),
        )
        try:
            await asyncio.wait_for(send, NOTICE_TIMEOUT_SECONDS)
        except (TelegramAPIError, TimeoutError) as error:
            logger.warning("whatsapp_newcomer_notice_failed error_type=%s", type(error).__name__)
        finally:
            await bot.session.close()


class LoggedNewcomerNotice:
    """Where the notice goes while the token or the admin id is missing."""

    async def tell(self, user_id: str, account: str) -> None:
        logger.info(
            "TELEGRAM_BOT_TOKEN or AVA_ADMIN_TELEGRAM_ID is not set, so this newcomer was only "
            "logged: user_id=%s account=%s",
            user_id,
            account,
        )


def newcomer_notice_from(settings: Settings) -> NewcomerNotice:
    if settings.telegram_bot_token and settings.admin_telegram_id:
        return TelegramNewcomerNotice(settings.telegram_bot_token, settings.admin_telegram_id)
    return LoggedNewcomerNotice()
