"""Telegram's plan reminders (bot/ending_reminders.py, bot/ending_lines.py, D138): the words
name the day and the way on, in every language; when Telegram fails for one person the
others still hear, a chat gone for good isn't tried again, and a busy one waits a round.
Yosan and Telegram are faked."""

import uuid
from typing import get_args

import pytest

import bot.ending_reminders as ending_reminders
from ava_client.plan_reminders import (
    PlanReminderJson,
    ReminderKindName,
    TelegramPlanReminderResponse,
)
from bot.ending_lines import ENDING_LINES, ending_text, kept_language
from bot.tell_terms import SECONDS_BETWEEN_SENDS

from ..support.telegram_errors import (
    chat_not_found,
    network_drop,
    token_revoked,
    too_many_requests,
)

FIRST_CHAT, SECOND_CHAT = 1, 2
ENDS_ON, GRATIS_ON = "2027-03-20", "2027-03-24"
DELETED_ON = "2027-04-23"  # D160: 30 days after the first frozen day, GRATIS_ON


def _reminder(kind: ReminderKindName) -> PlanReminderJson:
    return {
        "kind": kind,
        "ends_on": ENDS_ON,
        "gratis_on": GRATIS_ON,
        "frozen_on": GRATIS_ON,
        "deleted_on": DELETED_ON,
        "is_free_month_used": False,
    }


def test_ends_soon_names_the_last_day_and_how_to_renew() -> None:
    assert ending_text(_reminder("ends_soon"), "en", "/web") == (
        "Your Pribadi plan ends on 20 March 2027. Want to renew? Open the web's Plan page "
        "(send “/web”). Days you've paid for aren't lost."
    )


def test_the_last_day_names_the_first_day_on_gratis() -> None:
    text = ending_text(_reminder("last_day"), "id", "web")
    assert text.startswith("Hari ini hari terakhir paket Pribadimu. Mulai 24 Maret 2027 ")


def test_gratis_says_its_numbers_and_how_to_sign_up_again() -> None:
    assert ending_text(_reminder("on_gratis"), "en", "web") == (
        "You're on Gratis now: 3 AI questions a day and 10 receipt photos a month. "
        "Want Pribadi? Sign up on the web's Plan page. Send “web” for the link."
    )


def test_japanese_puts_no_space_between_its_sentences() -> None:
    assert "終了します。延長" in ending_text(_reminder("ends_soon"), "ja", "/web")


@pytest.mark.parametrize("kind", get_args(ReminderKindName.__value__))
def test_every_language_fills_every_reminder(kind: ReminderKindName) -> None:
    for language in ENDING_LINES:
        text = ending_text(_reminder(kind), language, "/web")
        assert "{" not in text and "/web" in text


def test_an_unknown_kept_language_reads_as_english() -> None:
    assert (kept_language("fr"), kept_language(None), kept_language("ja")) == ("en", "en", "ja")


def _due(telegram_user_id: int) -> TelegramPlanReminderResponse:
    reminder = _reminder("last_day")
    return {
        "user_id": str(uuid.uuid4()),
        "telegram_user_id": telegram_user_id,
        "language": "en",
        "reminder": reminder,
    }


TOLD: list[str] = []  # whose reminders the fake Yosan was told went


class FakeYosan:
    """Two reminders owed today."""

    due = (_due(FIRST_CHAT), _due(SECOND_CHAT))

    def __init__(self, _client: object) -> None:
        pass

    async def due_on_telegram(self) -> list[TelegramPlanReminderResponse]:
        return list(self.due)

    async def told(self, user_id: str, _reminder: PlanReminderJson) -> None:
        TOLD.append(user_id)


class FailingFirstChat:
    """Telegram, failing the first chat with `error`."""

    def __init__(self, error: Exception) -> None:
        self.error = error
        self.sent: list[int] = []

    async def send_message(self, chat_id: int, _text: str) -> None:
        if chat_id == FIRST_CHAT:
            raise self.error
        self.sent.append(chat_id)


class Telegram:
    """Telegram, taking every message."""

    def __init__(self) -> None:
        self.sent: list[int] = []

    async def send_message(self, chat_id: int, _text: str) -> None:
        self.sent.append(chat_id)


@pytest.fixture(autouse=True)
def fake_yosan(monkeypatch: pytest.MonkeyPatch) -> None:
    TOLD.clear()
    monkeypatch.setattr(ending_reminders, "PlanReminders", FakeYosan)


WAITS: list[float] = []  # the pauses the round took between sends


async def _no_wait(seconds: float) -> None:
    WAITS.append(seconds)


async def test_a_chat_gone_for_good_is_marked_told_and_the_next_person_still_hears() -> None:
    telegram = FailingFirstChat(chat_not_found(FIRST_CHAT))
    # The fakes stand in for aiogram's Bot and the AvaClient, which the loop only calls.
    delivered = await ending_reminders.send_ending_reminders(telegram, object(), _no_wait)  # type: ignore[arg-type]
    assert (delivered, telegram.sent) == (1, [SECOND_CHAT])
    assert TOLD == [due["user_id"] for due in FakeYosan.due]


@pytest.mark.parametrize("error", [too_many_requests(FIRST_CHAT), token_revoked(FIRST_CHAT)])
async def test_slow_down_or_a_revoked_token_stops_the_round_and_leaves_everyone_owed(
    error: Exception,
) -> None:
    telegram = FailingFirstChat(error)
    # As above: fakes for the Bot and the client.
    await ending_reminders.send_ending_reminders(telegram, object(), _no_wait)  # type: ignore[arg-type]
    assert (telegram.sent, TOLD) == ([], [])


async def test_a_network_drop_leaves_that_reminder_owed_and_the_next_person_still_hears() -> None:
    telegram = FailingFirstChat(network_drop(FIRST_CHAT))
    # As above: fakes for the Bot and the client.
    await ending_reminders.send_ending_reminders(telegram, object(), _no_wait)  # type: ignore[arg-type]
    assert (telegram.sent, TOLD) == ([SECOND_CHAT], [FakeYosan.due[1]["user_id"]])


async def test_a_bulk_round_waits_between_sends_as_tell_terms_does() -> None:
    WAITS.clear()
    telegram = Telegram()
    # As above: fakes for the Bot and the client.
    await ending_reminders.send_ending_reminders(telegram, object(), _no_wait)  # type: ignore[arg-type]
    assert (telegram.sent, WAITS) == ([FIRST_CHAT, SECOND_CHAT], [SECONDS_BETWEEN_SENDS])
