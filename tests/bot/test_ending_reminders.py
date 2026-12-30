"""Telegram's plan reminders (bot/ending_reminders.py, bot/ending_lines.py, D138): the words
name the days and the way on, in every language; when Telegram fails for one person the
others still hear, a chat gone for good isn't tried again, and a busy one waits a round.
Yosan and Telegram are faked."""

import re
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
from bot.language import Language
from bot.plan_lines import written_day
from bot.tell_terms import SECONDS_BETWEEN_SENDS
from whatsapp.plan_sign_up_lines import sign_up_here

from ..support.telegram_errors import (
    chat_not_found,
    network_drop,
    token_revoked,
    too_many_requests,
)

FIRST_CHAT, SECOND_CHAT = 1, 2
ENDS_ON, FROZEN_ON, DELETED_ON = "2027-03-20", "2027-03-24", "2027-04-23"  # as unpaid_dates


def _reminder(kind: ReminderKindName) -> PlanReminderJson:
    return {
        "kind": kind,
        "ends_on": ENDS_ON,
        "frozen_on": FROZEN_ON,
        "deleted_on": DELETED_ON,
        "restarted_at": None,
        "is_free_month_used": False,
        "first_day": None,
    }


ON_TELEGRAM = "Buka halaman Paket di web: kirim “/web” untuk tautannya."
WARNS: tuple[ReminderKindName, ...] = ("ends_soon", "last_day", "extra_day", "last_extra_day")


def test_ends_soon_names_the_last_day_the_freeze_and_the_deletion() -> None:
    assert ending_text(_reminder("ends_soon"), "id", "/web") == (
        "Masa pakai Yosan-mu berakhir 20 Maret 2027. Kalau tidak diperpanjang, akunmu dibekukan "
        "mulai 24 Maret 2027, lalu akun dan semua datanya dihapus 23 April 2027. " + ON_TELEGRAM
    )


def test_an_extra_day_names_the_last_one_which_is_before_the_freeze() -> None:
    text = ending_text(_reminder("extra_day"), "id", "/web")
    assert text.startswith("Kamu sedang memakai hari tambahan, sampai 23 Maret 2027.")


def test_a_free_month_used_before_is_named_on_an_extra_day_only() -> None:
    extra, last = _reminder("extra_day"), _reminder("last_extra_day")
    extra["is_free_month_used"] = last["is_free_month_used"] = True
    assert ending_text(extra, "id", "/web") == (
        "Bulan gratis sudah pernah dipakai dengan Telegram, nomor atau email ini, jadi kamu "
        "punya waktu sampai 23 Maret 2027. Kalau tidak diperpanjang, akunmu dibekukan mulai "
        "24 Maret 2027, lalu akun dan semua datanya dihapus 23 April 2027. " + ON_TELEGRAM
    )
    assert ending_text(last, "id", "/web") == ending_text(_reminder("last_extra_day"), "id", "/web")


def test_a_free_month_used_before_is_to_be_paid_on_whatsapp() -> None:
    extra = _reminder("extra_day")
    extra["is_free_month_used"] = True
    text = ending_text(extra, "id", "web", sign_up_here("id"))
    assert "sampai 23 Maret 2027 untuk membayar. Kalau tidak dibayar, akunmu dibekukan" in text


@pytest.mark.parametrize("kind", WARNS)
@pytest.mark.parametrize("language", list(ENDING_LINES))
def test_each_daily_reminder_names_both_days(kind: ReminderKindName, language: Language) -> None:
    text = ending_text(_reminder(kind), language, "/web")
    assert written_day(FROZEN_ON, language) in text
    assert written_day(DELETED_ON, language) in text


def test_the_last_warning_says_it_cannot_be_undone_and_how_to_keep_a_copy() -> None:
    text = ending_text(_reminder("before_deletion"), "id", "/web")
    assert "akan dihapus 23 April 2027 dan tidak bisa dikembalikan" in text
    assert "buka Akun di web, lalu Ekspor data" in text


def test_the_last_warning_says_paying_before_that_day_opens_it_again() -> None:
    """Telegram takes no payments (D140), so it says to renew."""
    reminder = _reminder("before_deletion")
    on_whatsapp = ending_text(reminder, "id", "web", sign_up_here("id"))
    assert "Bayar sebelum 23 April 2027 untuk membukanya lagi." in on_whatsapp
    on_telegram = ending_text(reminder, "id", "/web")
    assert "Perpanjang sebelum 23 April 2027 untuk membukanya lagi." in on_telegram


@pytest.mark.parametrize("kind", ["plan_started", "active_again"])
def test_a_plan_that_runs_names_its_last_day_and_asks_for_nothing(kind: ReminderKindName) -> None:
    text = ending_text(_reminder(kind), "id", "/web")
    assert "sampai 20 Maret 2027" in text
    assert "/web" not in text


def test_an_account_open_again_is_open_now_and_names_the_plans_days() -> None:
    reminder = _reminder("active_again")
    reminder["first_day"] = "2027-02-21"
    text = ending_text(reminder, "id", "/web")
    assert text.startswith("Akunmu sudah aktif lagi sekarang")
    assert "dari 21 Februari 2027 sampai 20 Maret 2027" in text


def test_whatsapp_goes_on_in_the_chat() -> None:
    text = ending_text(_reminder("last_day"), "id", "web", sign_up_here("id"))
    assert text.endswith("Untuk lanjut, kirim “perpanjang”.")


@pytest.mark.parametrize("is_free_month_used", [False, True])
@pytest.mark.parametrize("kind", get_args(ReminderKindName.__value__))
@pytest.mark.parametrize("language", list(ENDING_LINES))
def test_telegram_names_no_price_or_payment_and_every_day_is_filled(
    kind: ReminderKindName, language: Language, is_free_month_used: bool
) -> None:
    reminder = _reminder(kind)
    reminder["is_free_month_used"] = is_free_month_used
    text = ending_text(reminder, language, "/web")
    assert not re.search(r"\{|Rp|IDR|[0-9][.,][0-9]{3}|bayar|\bpa(y|id)\b|支払", text)  # D140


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


TOLD: list[str] = []  # whose reminders the fake Yosan was told are done with
DELIVERED: list[bool] = []  # and whether each one reached them


class FakeYosan:
    """Two reminders owed today."""

    due = (_due(FIRST_CHAT), _due(SECOND_CHAT))

    def __init__(self, _client: object) -> None:
        pass

    async def due_on_telegram(self) -> list[TelegramPlanReminderResponse]:
        return list(self.due)

    async def told(self, user_id: str, _reminder: PlanReminderJson, *, is_delivered: bool) -> None:
        TOLD.append(user_id)
        DELIVERED.append(is_delivered)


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
    DELIVERED.clear()
    monkeypatch.setattr(ending_reminders, "PlanReminders", FakeYosan)


WAITS: list[float] = []  # the pauses the round took between sends


async def _no_wait(seconds: float) -> None:
    WAITS.append(seconds)


async def test_a_chat_gone_for_good_is_done_with_but_nobody_was_told() -> None:
    telegram = FailingFirstChat(chat_not_found(FIRST_CHAT))
    # The fakes stand in for aiogram's Bot and the AvaClient, which the loop only calls.
    delivered = await ending_reminders.send_ending_reminders(telegram, object(), _no_wait)  # type: ignore[arg-type]
    assert (delivered, telegram.sent) == (1, [SECOND_CHAT])
    assert TOLD == [due["user_id"] for due in FakeYosan.due]
    assert DELIVERED == [False, True]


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
