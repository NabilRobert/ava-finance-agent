"""Sending one message from a once-a-minute loop (the daily summary, the holdings reminder,
the lost-sheet message) or from tell-terms, so one person's failure never holds up everyone
after them.

Each loop asks Yosan what's due and gets the same list, in the same order, every minute
until each item is marked done. So an error that leaves the loop early would hit the same
person first every minute, and nobody after them would ever be reached. `deliver` sorts
Telegram's answer:
- SENT: it reached Telegram;
- GONE: Telegram can't reach this person for good (they blocked the bot, the chat is gone,
  a bad request about this chat), so the caller marks the item done anyway and doesn't try
  them every minute;
- LATER: the network or Telegram's server failed for this one send, so the caller leaves
  the item for the next minute and goes on to the next person;
- SLOW_DOWN: Telegram asked the bot to slow down, so the caller marks nobody and ends the
  round; the rest wait for the next one;
- BOT_REFUSED: the error is about the bot, not the person (its token revoked or rotated,
  another copy polling), so every send would fail the same way: the caller marks nobody and
  ends the round (bug 184: it used to mark everyone gone for good).
ENDS_ROUND holds the last two.

Only the error's type is logged: its text can carry the chat id.
"""

import logging
from collections.abc import Awaitable
from enum import Enum
from typing import Final

from aiogram.exceptions import (
    TelegramAPIError,
    TelegramConflictError,
    TelegramNetworkError,
    TelegramRetryAfter,
    TelegramServerError,
    TelegramUnauthorizedError,
)

THIS_SEND_ONLY: Final = (TelegramNetworkError, TelegramServerError)
ABOUT_THE_BOT: Final = (TelegramUnauthorizedError, TelegramConflictError)
log = logging.getLogger(__name__)


class Delivery(Enum):
    SENT = "sent"
    GONE = "gone"
    LATER = "later"
    SLOW_DOWN = "slow_down"
    BOT_REFUSED = "bot_refused"


ENDS_ROUND: Final = frozenset({Delivery.SLOW_DOWN, Delivery.BOT_REFUSED})


async def deliver(sending: Awaitable[object], what: str) -> Delivery:
    """Awaits one Telegram send; `what` names it in the log ("a daily summary")."""
    try:
        await sending
    except TelegramRetryAfter:
        log.info("%s waits: Telegram says to slow down, so the round ends", what)
        return Delivery.SLOW_DOWN
    except ABOUT_THE_BOT as error:
        log.error("%s not sent: Telegram refused the bot itself: %s", what, type(error).__name__)
        return Delivery.BOT_REFUSED
    except THIS_SEND_ONLY as error:
        log.info("%s waits for the next round: %s", what, type(error).__name__)
        return Delivery.LATER
    except TelegramAPIError as error:
        log.info("%s can't be sent: %s", what, type(error).__name__)
        return Delivery.GONE
    return Delivery.SENT
