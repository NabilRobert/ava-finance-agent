"""The daily summary and the holdings reminder when Telegram fails for one person: everyone
after them is still reached, a chat gone for good is marked done so it isn't tried every
minute, a network drop leaves that person for the next minute, and Telegram saying to slow
down or refusing the bot ends the round with nobody marked (src/bot/delivery.py).

Yosan and Telegram are faked. The fake Yosan gives back what's due until it's marked done, as
the real one does, so a loop that stops at the first failure reaches nobody, ever."""

from typing import cast

import pytest
from aiogram import Bot

import bot.holding_deletion as holding_deletion
from ava_client import AvaClient
from bot.daily_summary import send_due_summaries

from ..support.telegram_errors import (
    chat_not_found,
    network_drop,
    token_revoked,
    too_many_requests,
)

FAILING_CHAT, OTHER_CHATS = 13, (42, 43)
ROUNDS = 3  # three minutes of the loop


def _due(telegram_user_id: int) -> dict[str, object]:
    """One due item, shaped for both loops: a summary and a reminder."""
    return {
        "user_id": f"u{telegram_user_id}",
        "telegram_user_id": telegram_user_id,
        "language": "en",
        "day": "2026-12-07",
        "is_today": False,
        "entry_count": 0,
        "totals": [],
        "top_spending": [],
        "delete_on": "2026-12-19",
    }


class FakeYosan:
    """The failing person first, as Yosan's ordered list would put them every minute."""

    def __init__(self, *_: object) -> None:
        self.waiting = [_due(FAILING_CHAT)] + [_due(chat) for chat in OTHER_CHATS]
        self.done: list[str] = []

    async def due_summaries(self) -> list[dict[str, object]]:
        return list(self.waiting)

    async def summary_sent(self, user_id: str, _day: str) -> None:
        self._mark_done(user_id)

    async def due_reminders(self) -> list[dict[str, object]]:
        return list(self.waiting)

    async def reminded(self, user_id: str) -> None:
        self._mark_done(user_id)

    def _mark_done(self, user_id: str) -> None:
        self.done.append(user_id)
        self.waiting = [item for item in self.waiting if item["user_id"] != user_id]


class FailingFirstChat:
    """Telegram, failing every message to `FAILING_CHAT` with `error`."""

    def __init__(self, error: Exception) -> None:
        self.error = error
        self.reached: list[int] = []

    async def send_message(self, chat_id: int, *_: object, **__: object) -> None:
        if chat_id == FAILING_CHAT:
            raise self.error
        self.reached.append(chat_id)


async def _run_summaries(telegram: FailingFirstChat, yosan: FakeYosan) -> None:
    for _ in range(ROUNDS):
        await send_due_summaries(cast(Bot, telegram), cast(AvaClient, yosan))


async def _run_reminders(
    telegram: FailingFirstChat, yosan: FakeYosan, monkeypatch: pytest.MonkeyPatch
) -> None:
    def holdings_of(_client: object) -> FakeYosan:
        return yosan

    monkeypatch.setattr(holding_deletion, "Holdings", holdings_of)
    for _ in range(ROUNDS):
        await holding_deletion.send_due_reminders(cast(Bot, telegram), cast(AvaClient, yosan))


async def test_a_chat_gone_for_good_doesnt_stop_the_summaries_for_the_people_after_it() -> None:
    telegram, yosan = FailingFirstChat(chat_not_found(FAILING_CHAT)), FakeYosan()
    await _run_summaries(telegram, yosan)
    assert telegram.reached == list(OTHER_CHATS)
    assert yosan.done == [f"u{chat}" for chat in (FAILING_CHAT, *OTHER_CHATS)]


async def test_a_network_drop_leaves_that_summary_for_later_and_reaches_the_rest() -> None:
    telegram, yosan = FailingFirstChat(network_drop(FAILING_CHAT)), FakeYosan()
    await _run_summaries(telegram, yosan)
    assert telegram.reached == list(OTHER_CHATS)
    assert [item["user_id"] for item in yosan.waiting] == [f"u{FAILING_CHAT}"]


@pytest.mark.parametrize("error", [too_many_requests(FAILING_CHAT), token_revoked(FAILING_CHAT)])
async def test_slow_down_or_a_revoked_token_ends_the_summary_round_marking_nobody(
    error: Exception,
) -> None:
    telegram, yosan = FailingFirstChat(error), FakeYosan()
    await _run_summaries(telegram, yosan)
    assert (telegram.reached, yosan.done) == ([], [])


async def test_a_chat_gone_for_good_doesnt_stop_the_reminders_for_the_people_after_it(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    telegram, yosan = FailingFirstChat(chat_not_found(FAILING_CHAT)), FakeYosan()
    await _run_reminders(telegram, yosan, monkeypatch)
    assert telegram.reached == list(OTHER_CHATS)
    assert yosan.done == [f"u{chat}" for chat in (FAILING_CHAT, *OTHER_CHATS)]


async def test_a_network_drop_leaves_that_reminder_for_later_and_reaches_the_rest(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    telegram, yosan = FailingFirstChat(network_drop(FAILING_CHAT)), FakeYosan()
    await _run_reminders(telegram, yosan, monkeypatch)
    assert telegram.reached == list(OTHER_CHATS)
    assert [item["user_id"] for item in yosan.waiting] == [f"u{FAILING_CHAT}"]


@pytest.mark.parametrize("error", [too_many_requests(FAILING_CHAT), token_revoked(FAILING_CHAT)])
async def test_slow_down_or_a_revoked_token_ends_the_reminder_round_marking_nobody(
    error: Exception, monkeypatch: pytest.MonkeyPatch
) -> None:
    telegram, yosan = FailingFirstChat(error), FakeYosan()
    await _run_reminders(telegram, yosan, monkeypatch)
    assert (telegram.reached, yosan.done) == ([], [])
