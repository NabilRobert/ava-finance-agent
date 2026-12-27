"""Telling the admin of a newcomer who signed up in the WhatsApp chat (D89, D23), or on
the web with WhatsApp as their first chat (D87).

As for a Telegram newcomer: in the admin's Telegram, as information, with the bot's Block
button (the bot answers the tap, whichever process sent the message). WhatsApp gives no
name Yosan keeps, so it names the Yosan id alone; never the phone number, which the admin
never sees.

Without the bot token or the admin's id the notice is only logged, as alerts are
(pipeline/alerts.py), and so with a token that isn't shaped like one: checked once at the
start, since aiogram refuses it with an error no send would catch (bug 72). A notice that
fails or is slow is logged and dropped: it never stops the person's sign-up.
"""

import asyncio
import logging
from dataclasses import dataclass
from typing import Literal, Protocol

from aiogram import Bot
from aiogram.client.session.base import BaseSession
from aiogram.exceptions import TelegramAPIError
from aiogram.utils.token import TokenValidationError, validate_token

from ava.deletion.owners import BLOCK_GRACE
from bot.decisions import block_button
from pipeline.settings import Settings

NOTICE_TIMEOUT_SECONDS = 10  # the welcome waits for it, so a slow Telegram can't hold it

logger = logging.getLogger(__name__)

JoinedBy = Literal["whatsapp_chat", "web_sign_up"]
"""Where the newcomer started: "setuju" in the chat (D89), or the web then "YA" (D87)."""
JOINED: dict[JoinedBy, str] = {
    "whatsapp_chat": "Someone new joined Yosan through WhatsApp.",
    "web_sign_up": "Someone new joined Yosan on the web, with WhatsApp as their first chat.",
}


def newcomer_text(user_id: str, joined_by: JoinedBy) -> str:
    """Plain text, as the bot's newcomer notice (bot/replies.py: newcomer_notice)."""
    return (
        f"{JOINED[joined_by]}\n"
        "Name: none (WhatsApp gives no name Yosan keeps)\n"
        f"Yosan user id: {user_id}\n"
        "Block them below only for abuse: the account shuts, and its data is deleted "
        f"{BLOCK_GRACE.days} days later unless you unblock it."
    )


class NewcomerNotice(Protocol):
    async def tell(self, user_id: str, joined_by: JoinedBy) -> None: ...


@dataclass(frozen=True)
class TelegramNewcomerNotice:
    """Sends through Telegram's Bot API; tests pass a fake session, so nothing leaves."""

    token: str
    admin_telegram_id: int
    session: BaseSession | None = None

    async def tell(self, user_id: str, joined_by: JoinedBy) -> None:
        bot = Bot(self.token, session=self.session) if self.session else Bot(self.token)
        send = bot.send_message(
            self.admin_telegram_id,
            newcomer_text(user_id, joined_by),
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

    async def tell(self, user_id: str, joined_by: JoinedBy) -> None:
        logger.info(
            "TELEGRAM_BOT_TOKEN or AVA_ADMIN_TELEGRAM_ID is not set, so this newcomer was only "
            "logged: user_id=%s joined_by=%s",
            user_id,
            joined_by,
        )


def newcomer_notice_from(settings: Settings) -> NewcomerNotice:
    token = usable_bot_token(settings.telegram_bot_token)
    admin_telegram_id = settings.admin_telegram_id
    if token is None or not admin_telegram_id:
        return LoggedNewcomerNotice()
    return TelegramNewcomerNotice(token, admin_telegram_id)


def usable_bot_token(token: str | None) -> str | None:
    """The token, checked once here since aiogram's refusal escapes every send (bug 72);
    None when it's missing or isn't shaped like one, so notices are only logged."""
    if not token:
        return None
    try:
        validate_token(token)
    except TokenValidationError:
        logger.warning(
            "TELEGRAM_BOT_TOKEN isn't a bot token (copy it again from @BotFather), so "
            "Telegram notices from the WhatsApp service are only logged"
        )
        return None
    return token
