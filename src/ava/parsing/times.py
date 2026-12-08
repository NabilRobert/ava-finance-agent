"""A time of day written in an entry message: "nonton 90rb jam 19.30" was at half past seven.

Read, like dates.py, only in forms that can't be money:
- after "jam", "pukul" or "pkl": "jam 7", "jam 19.30", "pukul 7 malam";
- hours and minutes with a colon: "19:30";
- with am or pm: "7pm", "7.30 pm".
A bare "19.30" stays out: it is as likely Rp19.300.

Pagi, siang, sore and malam say which half of the day "jam 7" means, as people say them:
"jam 1 siang" is 13:00, "jam 4 sore" 16:00, "jam 7 malam" 19:00, "jam 2 malam" 02:00.
"""

import re
from dataclasses import dataclass
from datetime import time
from typing import Final

_PART_OF_DAY: Final = r"(?:\s*(?P<part>am|pm|pagi|siang|sore|malam)(?![a-z]))?"
# A time ends at a space or the text's end: "jam 12rb" is "3 jam" of parking, then Rp12.000.
_ENDS: Final = r"(?![a-z\d])"
_LABELLED: Final = re.compile(
    r"(?<![a-z])(?:jam|pukul|pkl)\.?\s*(?P<hour>\d{1,2})(?:[.:](?P<minute>\d{2}))?"
    + _PART_OF_DAY
    + _ENDS
)
_WITH_COLON: Final = re.compile(
    r"(?<![\d:.])(?P<hour>\d{1,2}):(?P<minute>\d{2})(?!:)" + _PART_OF_DAY + _ENDS
)
_WITH_AM_PM: Final = re.compile(
    r"(?<![\d:.])(?P<hour>\d{1,2})(?:[.:](?P<minute>\d{2}))?\s*(?P<part>am|pm)(?![a-z])"
)
NOON: Final = 12
HOURS_IN_DAY: Final = 24
LAST_MINUTE: Final = 59
LAST_SMALL_HOUR_OF_NIGHT: Final = 5  # "jam 2 malam" is 02:00; "jam 7 malam" is 19:00
LAST_HOUR_OF_SIANG: Final = 4  # "jam 1 siang" to "jam 4 siang" are after noon


@dataclass(frozen=True)
class SaidTime:
    """A time of day as the message wrote it, and where."""

    start: int
    end: int
    at: time


def _afternoon(hour: int) -> int:
    return hour + NOON if hour < NOON else hour


def _on_the_clock(hour: int, part: str | None) -> int | None:
    """The 24-hour hour, or None for an hour the part of day can't have ("13 pm")."""
    if part is None:
        return hour if hour < HOURS_IN_DAY else None
    if not 1 <= hour <= NOON:
        return None
    if part in ("am", "pagi"):
        return 0 if hour == NOON else hour
    if part == "siang":
        return _afternoon(hour) if hour <= LAST_HOUR_OF_SIANG else hour
    if part == "malam" and (hour == NOON or hour <= LAST_SMALL_HOUR_OF_NIGHT):
        return 0 if hour == NOON else hour
    return _afternoon(hour)  # pm, sore, and malam's evening hours


def _from_match(match: re.Match[str]) -> SaidTime | None:
    minute = int(match["minute"]) if match["minute"] else 0
    hour = _on_the_clock(int(match["hour"]), match["part"])
    if hour is None or minute > LAST_MINUTE:
        return None
    return SaidTime(match.start(), match.end(), time(hour, minute))


def find_time(cleaned: str) -> SaidTime | None:
    """The first time of day the message writes; None for none, or one no clock shows."""
    for pattern in (_LABELLED, _WITH_COLON, _WITH_AM_PM):
        match = pattern.search(cleaned)
        if match is not None:
            return _from_match(match)
    return None
