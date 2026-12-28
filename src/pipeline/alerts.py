"""Alerts: one short Telegram message to the admin's account, and to no one else (D7, D23).

The bot token and the admin's Telegram id come from .env (TELEGRAM_BOT_TOKEN,
AVA_ADMIN_TELEGRAM_ID). Without them an alert is written to the log instead, so a
laptop without the token still runs every job. Messages hold names, counts and error
types only, never an exception's text: a connection error can carry a database URL.

A condition that stays true (a failure-rate spike, a service gone quiet) would alert every
hour; `AlertLog` lets the same alert through at most once per REPEAT_INTERVAL, as
systems-monitoring's Alertmanager does with its 4-hour repeat.
"""

import asyncio
import logging
import threading
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Protocol

import duckdb
from aiogram import Bot
from aiogram.client.session.base import BaseSession

from pipeline.settings import Settings

REPEAT_INTERVAL = timedelta(hours=4)  # systems-monitoring's Alertmanager repeat_interval
ALERT_LOG_DDL = """CREATE TABLE IF NOT EXISTS alerts_sent (
    alert_key VARCHAR PRIMARY KEY, sent_at TIMESTAMPTZ NOT NULL)"""

logger = logging.getLogger(__name__)


class Alerts(Protocol):
    def send(self, text: str) -> None: ...


@dataclass(frozen=True)
class TelegramAlerts:
    """Sends through Telegram's Bot API; tests pass a fake session, so nothing leaves."""

    token: str = field(repr=False)  # never in a log line or a printed setting
    admin_telegram_id: int
    session: BaseSession | None = None

    def send(self, text: str) -> None:
        try:
            asyncio.get_running_loop()
        except RuntimeError:  # called from plain code: the usual case
            asyncio.run(self._send(text))
            return
        # Called from async code (the owner jobs, the price fetch), where asyncio.run would
        # raise: a worker thread has no loop of its own. The job waits for the send.
        sender = threading.Thread(target=asyncio.run, args=(self._send(text),))
        sender.start()
        sender.join()

    async def _send(self, text: str) -> None:
        bot = Bot(self.token, session=self.session) if self.session else Bot(self.token)
        try:
            # Plain text, no parse mode: nothing in an alert can turn into markup.
            await bot.send_message(self.admin_telegram_id, text, parse_mode=None)
        finally:
            await bot.session.close()


class LoggedAlerts:
    """Where alerts go while the token or the admin id is missing."""

    def send(self, text: str) -> None:
        logger.error(
            "TELEGRAM_BOT_TOKEN or AVA_ADMIN_TELEGRAM_ID is not set, so this alert was only "
            "logged: %s",
            text,
        )


def telegram_alerts(settings: Settings) -> TelegramAlerts | None:
    """None while the token or the admin id is missing: for an alert that can hold a name,
    which mustn't be logged instead."""
    if settings.telegram_bot_token and settings.admin_telegram_id:
        return TelegramAlerts(settings.telegram_bot_token, settings.admin_telegram_id)
    return None


def alerts_from(settings: Settings) -> Alerts:
    return telegram_alerts(settings) or LoggedAlerts()


class AlertLog:
    """When each alert was last sent, kept in the warehouse."""

    def __init__(self, warehouse: duckdb.DuckDBPyConnection) -> None:
        self._warehouse = warehouse
        warehouse.execute(ALERT_LOG_DDL)

    def send_unless_recent(self, alerts: Alerts, key: str, text: str, now: datetime) -> bool:
        """Sends the alert unless the same key was sent within REPEAT_INTERVAL."""
        row = self._warehouse.execute(
            "SELECT sent_at FROM alerts_sent WHERE alert_key = ?", [key]
        ).fetchone()
        if row is not None and now - row[0] < REPEAT_INTERVAL:
            return False
        alerts.send(text)
        self._warehouse.execute(
            "INSERT INTO alerts_sent VALUES (?, ?) "
            "ON CONFLICT (alert_key) DO UPDATE SET sent_at = excluded.sent_at",
            [key, now],
        )
        return True
