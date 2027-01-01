"""The time zone a person's days follow until they set their own (D43). Its own module, so
the plans and the gates can read it without importing the approvals and deletion code."""

from datetime import date, datetime
from typing import Final
from zoneinfo import ZoneInfo

# Telegram doesn't say where someone is. Ava reads rupiah, so its people start on
# Jakarta time; otherwise "today" would be yesterday before 07:00 there.
DEFAULT_TIME_ZONE: Final = "Asia/Jakarta"


def default_day(now: datetime) -> date:
    """The day it is in Jakarta at `now` (any time zone), for code that doesn't know the
    person's own zone. The server's own date is UTC's: still yesterday there until 07:00."""
    return now.astimezone(ZoneInfo(DEFAULT_TIME_ZONE)).date()
