"""What both chats say when Yosan refuses because the account is frozen, on every path that
records or asks: paused at the person's request (D102), or frozen for not paying (D160).

Yosan's refusal is `{"status": "refused", "reason": "frozen"}` or `"unpaid"`, the second with
the days it froze and is deleted, and HTTP 403. Most paths get it parsed (a draft, a holding,
a sheet answer: `read_frozen`); the few that call a route through `AvaClient.call` get the
raw response (`read_frozen_response`). A path that says its line later passes the `Frozen`
on, so the days aren't lost.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Final

import httpx
from aiogram.types import CallbackQuery, Message, User

from ava.parsing.plan_words import RENEW_WORDS
from ava_client import json_object
from ava_client.deletion_day import NamedDayJson
from bot.frozen_lines import UNPAID_LINES
from bot.language import Language, language_of
from bot.plan_lines import on_deletion_day, written_day
from bot.plan_texts import Channel, load_texts
from bot.replies import LINES
from bot.told_days import note_written

REQUESTED: Final = "frozen"  # Yosan's RefusalReason for an account paused at their request
UNPAID: Final = "unpaid"  # and for one frozen for not paying
FORBIDDEN: Final = 403  # the status Yosan refuses a frozen account with
MAX_ALERT_CHARS: Final = 200  # Telegram's limit for the text of a tapped button's alert


@dataclass(frozen=True)
class InChat:
    """Which chat a line is for, and its language."""

    language: Language
    channel: Channel


def on_telegram(who: User | None) -> InChat:
    return InChat(language_of(who), "telegram")


@dataclass(frozen=True)
class Frozen:
    """Yosan's refusal because the account is frozen."""

    # ISO days. No `frozen_on`: paused at their request (D102). No `deleted_on`: that, or
    # Yosan has no day to name now.
    frozen_on: str | None = None
    deleted_on: str | None = None
    # What to tell Yosan once a reply naming `deleted_on` went (told_days.py); None: no day.
    named: NamedDayJson | None = None

    def line(self, chat: InChat) -> str:
        line = self._words(chat)
        if self.named is not None:
            note_written(line, self.named)
        return line

    def _words(self, chat: InChat) -> str:
        if self.frozen_on is None:
            return LINES[chat.language].frozen
        return UNPAID_LINES[chat.language][chat.channel].format(
            frozen_on=written_day(self.frozen_on, chat.language),
            on_deletion_day=on_deletion_day(self.deleted_on, chat.language),
            renew_word=RENEW_WORDS[chat.language],
            **load_texts(chat.language).names,
        )


def read_frozen(answer: Mapping[str, object]) -> Frozen | None:
    """The freeze Yosan refused for; None for any other answer."""
    reason = answer.get("reason")
    if reason == UNPAID:
        return _unpaid(answer)
    return Frozen() if reason == REQUESTED else None


def _unpaid(answer: Mapping[str, object]) -> Frozen:
    frozen_on, deleted_on = str(answer["frozen_on"]), _text(answer["deleted_on"])
    if deleted_on is None:
        return Frozen(frozen_on)
    named = NamedDayJson(
        user_id=str(answer["user_id"]),
        deleted_on=deleted_on,
        turned_down_at=_text(answer["turned_down_at"]),
    )
    return Frozen(frozen_on, deleted_on, named)


def _text(value: object) -> str | None:
    """None stays None: Yosan gave no such day."""
    return None if value is None else str(value)


def is_unpaid(answer: Mapping[str, object]) -> bool:
    """Frozen for not paying, where paying and asking about the plan still work (D160)."""
    return answer.get("reason") == UNPAID


def read_frozen_response(response: httpx.Response) -> Frozen | None:
    """`read_frozen` for an answer not parsed yet; None for anything that isn't a refusal
    in JSON (an error page from a proxy, say)."""
    if response.status_code != FORBIDDEN:
        return None
    try:
        body = json_object(response.json())
    except (ValueError, TypeError):  # not JSON at all, or JSON but not an object
        return None
    return read_frozen(body)


async def alert(callback: CallbackQuery, shown: Message, text: str) -> None:
    """`text` as the tapped button's alert, or as a message when it is too long for one."""
    if len(text) <= MAX_ALERT_CHARS:
        await callback.answer(text, show_alert=True)
        return
    await callback.answer()
    await shown.answer(text)
