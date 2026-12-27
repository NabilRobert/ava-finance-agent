"""Telling the owner on Telegram, at once, that a WhatsApp joined their account (bug 138d).

A web session alone, perhaps an intruder's, can make a WhatsApp code and send it from any
phone: for someone with Telegram it connects at the "YA". So every connection or
replacement on such an account is told in their Telegram, with a "Not me" that disconnects
that WhatsApp and signs out every browser (the bot answers the tap: bot/signin.py), even
when the owner did it themself. Ava's confirmation names the Telegram and the connection
(ava/whatsapp/owner_telegram.py).

As the admin's newcomer notice (admin_notice.py): sent through Telegram's Bot API with the
bot's token, logged without one, and a send that fails or is slow is logged and dropped. It
never undoes the connection, which Ava has already made.
"""

import asyncio
import logging
from dataclasses import dataclass
from typing import Protocol

from aiogram import Bot
from aiogram.client.session.base import BaseSession
from aiogram.exceptions import TelegramAPIError

from ava_client.whatsapp import OwnerTelegramJson
from bot.signin import not_me_whatsapp_button
from bot.signin_lines import signin_lines_in
from pipeline.settings import Settings
from whatsapp.admin_notice import NOTICE_TIMEOUT_SECONDS, usable_bot_token

logger = logging.getLogger(__name__)


class OwnerNotice(Protocol):
    async def tell_whatsapp_connected(self, owner: OwnerTelegramJson, /) -> None: ...


@dataclass(frozen=True)
class TelegramOwnerNotice:
    """Sends through Telegram's Bot API; tests pass a fake session, so nothing leaves."""

    token: str
    session: BaseSession | None = None

    async def tell_whatsapp_connected(self, owner: OwnerTelegramJson, /) -> None:
        lines = signin_lines_in(owner["language"])
        bot = Bot(self.token, session=self.session) if self.session else Bot(self.token)
        send = bot.send_message(
            owner["telegram_user_id"],
            lines.whatsapp_notice,
            parse_mode=None,
            reply_markup=not_me_whatsapp_button(lines, owner["connection_mark"]),
        )
        try:
            await asyncio.wait_for(send, NOTICE_TIMEOUT_SECONDS)
        except (TelegramAPIError, TimeoutError) as error:
            logger.warning("whatsapp_owner_notice_failed error_type=%s", type(error).__name__)
        finally:
            await bot.session.close()


class LoggedOwnerNotice:
    """Where the notice goes while the bot token is missing: a warning, since the owner
    isn't told."""

    async def tell_whatsapp_connected(self, _owner: OwnerTelegramJson, /) -> None:
        logger.warning(
            "TELEGRAM_BOT_TOKEN is not set, so a WhatsApp connected to an account with "
            "Telegram was not told there (bug 138d)"
        )


def owner_notice_from(settings: Settings) -> OwnerNotice:
    token = usable_bot_token(settings.telegram_bot_token)
    return LoggedOwnerNotice() if token is None else TelegramOwnerNotice(token)
