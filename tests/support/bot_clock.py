"""The bot's clock, held still: a card or notice leaves out the year of a day in the current
year (bot/layout.py), so a test that expects "Mon 7 Dec" has to say which year it is."""

from datetime import UTC, date, datetime, time, tzinfo
from typing import Self

import pytest

from bot import layout

NOON = time(12, tzinfo=UTC)  # the same day in UTC and in Jakarta


def pin_bot_today(monkeypatch: pytest.MonkeyPatch, day: date) -> None:
    """The bot writes its days as if today were this day, whatever the real date is."""
    pin_bot_clock(monkeypatch, datetime.combine(day, NOON))


def pin_bot_clock(monkeypatch: pytest.MonkeyPatch, moment: datetime) -> None:
    """The same for one moment (with its time zone), for the hours when the server's day
    isn't the person's."""

    class _PinnedClock(datetime):
        @classmethod
        def now(cls, tz: tzinfo | None = None) -> Self:
            return cls.fromtimestamp(moment.timestamp(), tz)

    monkeypatch.setattr(layout, "datetime", _PinnedClock)
