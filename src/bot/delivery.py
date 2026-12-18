"""Sending one message from a once-a-minute loop (the daily summary, the holdings reminder,
the lost-sheet message), so one person's failure never holds up everyone after them.

Each loop asks Yosan what's due and gets the same list, in the same order, every minute
until each item is marked done. So an error that leaves the loop early would hit the same
person first every minute, and nobody after them would ever be reached. `deliver` sorts
Telegram's answer into three:
- SENT: it reached Telegram;
- GONE: Telegram can't reach the person for good (they blocked the bot, the chat is gone),
  so the caller marks the item done anyway and doesn't try them every minute;
- LATER: Telegram is busy or unreachable for now, so the caller leaves the item for the next
  minute and goes on to the next person.

Only the error's type is logged: its text can carry the chat id.
"""

import logging
from collections.abc import Awaitable
from enum import Enum

from aiogram.exceptions import (
    TelegramAPIError,
    TelegramNetworkError,
    TelegramRetryAfter,
    TelegramServerError,
)

FOR_NOW = (TelegramRetryAfter, TelegramNetworkError, TelegramServerError)
log = logging.getLogger(__name__)


class Delivery(Enum):
    SENT = "sent"
    GONE = "gone"
    LATER = "later"


async def deliver(sending: Awaitable[object], what: str) -> Delivery:
    """Awaits one Telegram send; `what` names it in the log ("a daily summary")."""
    try:
        await sending
    except FOR_NOW as error:
        log.info("%s waits for the next round: %s", what, type(error).__name__)
        return Delivery.LATER
    except TelegramAPIError as error:
        log.info("%s can't be sent: %s", what, type(error).__name__)
        return Delivery.GONE
    return Delivery.SENT
