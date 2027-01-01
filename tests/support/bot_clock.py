"""The bot's today, held still: a card or notice leaves out the year of a day in the current
year (bot/layout.py), so a test that expects "Mon 7 Dec" has to say which year it is."""

from datetime import date
from typing import Self

import pytest

from bot import layout


def pin_bot_today(monkeypatch: pytest.MonkeyPatch, day: date) -> None:
    """The bot writes its days as if today were this day, whatever the real date is."""

    class _PinnedDate(date):
        @classmethod
        def today(cls) -> Self:
            return cls(day.year, day.month, day.day)

    monkeypatch.setattr(layout, "date", _PinnedDate)
