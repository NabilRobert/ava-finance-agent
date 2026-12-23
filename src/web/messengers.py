"""How the web back end messages people on Telegram: the admin, a newcomer's setup, and
one person's notices. Each sends through the bot's token, in plain text (a name or entry
in a message is whatever someone typed), and a message that can't be sent never fails
the request that caused it. Tests pass recorders instead (`Messengers`).
"""

import logging
from dataclasses import dataclass

from aiogram import Bot
from aiogram.exceptions import TelegramAPIError
from aiogram.types import InlineKeyboardMarkup

from bot.replies import lines_in
from bot.setup import step as setup_step
from web.state import NotifyAdmin, StartSetup, TellPerson, TellWithButtons

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class Messengers:
    """Stand-ins for the Telegram senders; any left None uses the bot."""

    start_setup: StartSetup | None = None
    tell_person: TellPerson | None = None
    tell_with_buttons: TellWithButtons | None = None


NO_MESSENGERS = Messengers()


def telegram_notifier(bot: Bot | None, admin_telegram_id: int | None) -> NotifyAdmin:
    """Messages the admin, and only the admin; a failed notice never fails the request."""

    async def notify(text: str, buttons: InlineKeyboardMarkup | None) -> None:
        if bot is None or admin_telegram_id is None:
            return
        try:
            # Plain text: a notice carries a name the newcomer typed.
            await bot.send_message(admin_telegram_id, text, parse_mode=None, reply_markup=buttons)
        except TelegramAPIError as error:
            log.warning("The admin notice wasn't sent: %s", type(error).__name__)

    return notify


def telegram_teller(bot: Bot | None) -> TellPerson:
    """Messages one person in plain text; a message that can't be sent never fails the
    request that caused it."""

    async def tell(telegram_user_id: int, text: str) -> None:
        if bot is None:
            return
        try:
            await bot.send_message(telegram_user_id, text, parse_mode=None)
        except TelegramAPIError as error:
            log.warning("The person's notice wasn't sent: %s", type(error).__name__)

    return tell


def telegram_setup_starter(bot: Bot | None) -> StartSetup:
    """The setup's first question and buttons, as the bot asks them (bot/setup.py); a
    message that can't be sent never fails the approval."""

    async def start(telegram_user_id: int, language: str | None) -> None:
        if bot is None:
            return
        text, buttons = setup_step([], lines_in(language))
        try:
            await bot.send_message(telegram_user_id, text, reply_markup=buttons, parse_mode=None)
        except TelegramAPIError as error:
            log.warning("The setup wasn't sent: %s", type(error).__name__)

    return start


def telegram_button_teller(bot: Bot | None) -> TellWithButtons:
    """Messages one person in plain text with buttons; never fails the request."""

    async def tell(telegram_user_id: int, text: str, buttons: InlineKeyboardMarkup) -> None:
        if bot is None:
            return
        try:
            await bot.send_message(telegram_user_id, text, reply_markup=buttons, parse_mode=None)
        except TelegramAPIError as error:
            log.warning("The person's notice wasn't sent: %s", type(error).__name__)

    return tell
