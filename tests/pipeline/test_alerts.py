"""Alerts: to the admin's Telegram account only, never an error's text, repeats held back."""

import logging
from datetime import UTC, datetime, timedelta

import duckdb
import pytest
from aiogram.methods import SendMessage
from typer.testing import CliRunner

from pipeline import cli
from pipeline.alerts import (
    REPEAT_INTERVAL,
    AlertLog,
    Alerts,
    LoggedAlerts,
    TelegramAlerts,
    alerts_from,
)
from pipeline.settings import Settings

from ..support.fake_telegram import FAKE_TOKEN, FakeSession

ADMIN_ID = 777
NOW = datetime(2026, 12, 20, 9, tzinfo=UTC)


class RecordedAlerts:
    def __init__(self) -> None:
        self.texts: list[str] = []

    def send(self, text: str) -> None:
        self.texts.append(text)


def test_an_alert_fired_on_purpose_reaches_the_admin_as_plain_text() -> None:
    session = FakeSession()
    TelegramAlerts(FAKE_TOKEN, ADMIN_ID, session=session).send("test alert <b>")
    [message] = session.sent
    assert isinstance(message, SendMessage)
    assert (message.chat_id, message.text, message.parse_mode) == (ADMIN_ID, "test alert <b>", None)


async def test_an_alert_sent_from_async_code_still_goes(  # the owner jobs and the price fetch
) -> None:
    session = FakeSession()
    TelegramAlerts(FAKE_TOKEN, ADMIN_ID, session=session).send("a deletion happened")
    [message] = session.sent
    assert isinstance(message, SendMessage)
    assert message.text == "a deletion happened"


def test_alerts_go_to_telegram_only_with_both_the_token_and_the_admin_id() -> None:
    with_both = Settings(
        _env_file=None,  # pyright: ignore[reportCallIssue]
        telegram_bot_token=FAKE_TOKEN,
        admin_telegram_id=ADMIN_ID,
    )
    without_admin = Settings(_env_file=None, telegram_bot_token=FAKE_TOKEN)  # pyright: ignore[reportCallIssue]
    assert isinstance(alerts_from(with_both), TelegramAlerts)
    assert isinstance(alerts_from(without_admin), LoggedAlerts)


def test_the_bot_token_is_never_printed() -> None:
    assert FAKE_TOKEN not in repr(TelegramAlerts(FAKE_TOKEN, ADMIN_ID))


def test_without_a_token_an_alert_is_logged_and_says_what_to_set(
    caplog: pytest.LogCaptureFixture,
) -> None:
    with caplog.at_level(logging.ERROR):
        LoggedAlerts().send("the hourly run failed")
    assert "TELEGRAM_BOT_TOKEN" in caplog.text and "the hourly run failed" in caplog.text


def test_the_same_alert_goes_out_once_per_repeat_interval() -> None:
    log, alerts = AlertLog(duckdb.connect()), RecordedAlerts()
    sent = [
        log.send_unless_recent(alerts, "stale", "stale source", NOW),
        log.send_unless_recent(alerts, "stale", "stale source", NOW + timedelta(hours=1)),
        log.send_unless_recent(alerts, "spike", "failure spike", NOW + timedelta(hours=1)),
        log.send_unless_recent(alerts, "stale", "stale source", NOW + REPEAT_INTERVAL),
    ]
    assert sent == [True, False, True, True]
    assert alerts.texts == ["stale source", "failure spike", "stale source"]


def test_the_alert_test_command_sends_one_alert_on_purpose(monkeypatch: pytest.MonkeyPatch) -> None:
    session = FakeSession()

    def to_fake_telegram(_settings: Settings) -> Alerts:
        return TelegramAlerts(FAKE_TOKEN, ADMIN_ID, session)

    monkeypatch.setattr(cli, "alerts_from", to_fake_telegram)
    result = CliRunner().invoke(cli.app, ["alert-test"])
    assert result.exit_code == 0
    assert [getattr(method, "text", None) for method in session.sent] == [cli.TEST_ALERT]


def test_the_alert_test_command_fails_without_a_token(monkeypatch: pytest.MonkeyPatch) -> None:
    def logged_only(_settings: Settings) -> Alerts:
        return LoggedAlerts()

    monkeypatch.setattr(cli, "alerts_from", logged_only)
    result = CliRunner().invoke(cli.app, ["alert-test"])
    assert result.exit_code == 1
