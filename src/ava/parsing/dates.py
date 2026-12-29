"""A date written in an entry message (P6): "nonton 90rb tgl 16 dec" is spent on the 16th.

Only forms that can't be money are read, because a wrong date moves a total as surely as a
wrong amount (P3):
- a day and a month's name, Indonesian or English, short or long: "16 dec", "16 desember",
  "tgl 16 des 2026";
- a day and month in digits after "tgl"/"tanggal" ("tgl 16/12"), or with a year ("16/12/2026").
  A bare "1/2" stays out: it is as likely half a kilo;
- a day alone after "tgl"/"tanggal": "tgl 16";
- a day word: "kemarin" (yesterday), "kemarin lusa" (the day before), "tadi malam" (last
  night), "hari ini" (today), and 昨日, おととい and 今日 in Japanese. "semalam" is left out:
  it also means "one night" ("hotel semalam 500rb"). A Japanese word counts only standing
  alone, since Japanese has no spaces: "今日のおすすめ" is a dish's name. 昨日 and おととい
  may take の ("昨日のランチ"), and the の, or a 、 after the word, goes with them. Opening
  the message, the kanji 昨日 and 一昨日 are read glued to the next word too ("昨日コーヒー").

The message only says the day; the person's own today decides the year (or the month), so
reading and resolving are apart: find_date reads, SaidDate.on(today) resolves, taking the
nearest such day to today ("16 dec" written on 8 Dec is this December; "30 dec" written on
5 Jan is last December). dateparser was the library option and was turned down: its search
through free text reads the other numbers in a money message as dates.
"""

import re
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Final

from ava.request.fields import FIRST_DAY, LAST_DAY

MONTHS: Final = {
    **dict.fromkeys(("jan", "januari", "january"), 1),
    **dict.fromkeys(("feb", "februari", "february"), 2),
    **dict.fromkeys(("mar", "maret", "march"), 3),
    **dict.fromkeys(("apr", "april"), 4),
    **dict.fromkeys(("mei", "may"), 5),
    **dict.fromkeys(("jun", "juni", "june"), 6),
    **dict.fromkeys(("jul", "juli", "july"), 7),
    **dict.fromkeys(("agu", "agt", "agustus", "aug", "august"), 8),
    **dict.fromkeys(("sep", "sept", "september"), 9),
    **dict.fromkeys(("okt", "oktober", "oct", "october"), 10),
    **dict.fromkeys(("nov", "november"), 11),
    **dict.fromkeys(("des", "desember", "dec", "december"), 12),
}
DAYS_BACK: Final = {
    "kemarin lusa": 2,
    "kemaren lusa": 2,
    "kmrn lusa": 2,
    "kemarin": 1,
    "kemaren": 1,
    "kmrn": 1,
    "tadi malam": 1,
    "tadi malem": 1,
    "td malam": 1,
    "td malem": 1,
    "day before yesterday": 2,
    "yesterday": 1,
    "hari ini": 0,
    "today": 0,
}
JAPANESE_DAYS_BACK: Final = {
    "一昨日": 2,
    "おととい": 2,
    "昨日": 1,
    "きのう": 1,
    "今日": 0,
    "きょう": 0,
}

_LABEL: Final = r"(?:(?<![a-z])(?:tgl|tanggal)\.?\s*)"
_MONTH_NAMES: Final = "|".join(sorted(MONTHS, key=len, reverse=True))
_NAMED: Final = re.compile(
    rf"{_LABEL}?(?<![\d/])(?P<day>\d{{1,2}})\s*(?P<month>{_MONTH_NAMES})(?![a-z])"
    r"(?:\s+(?P<year>\d{4})(?!\d))?"
)
_DIGITS_WITH_LABEL: Final = re.compile(
    rf"{_LABEL}(?P<day>\d{{1,2}})[/-](?P<month>\d{{1,2}})(?:[/-](?P<year>\d{{4}}))?(?![\d/])"
)
_DIGITS_WITH_YEAR: Final = re.compile(
    r"(?<![\d/])(?P<day>\d{1,2})/(?P<month>\d{1,2})/(?P<year>\d{4})(?![\d/])"
)
_DAY_ALONE: Final = re.compile(rf"{_LABEL}(?P<day>\d{{1,2}})(?![\d/])")
# Longest first, so "kemarin lusa" is read whole and not as "kemarin".
_DAY_WORDS: Final = "|".join(sorted(DAYS_BACK, key=len, reverse=True)).replace(" ", r"\s")
_RELATIVE: Final = re.compile(rf"(?<![a-z])(?P<words>{_DAY_WORDS})(?![a-z])")
_KANA_OR_KANJI: Final = "\u3040-\u30ff\u4e00-\u9fff"
_JAPANESE_DAYS_AGO: Final = "|".join(
    sorted((word for word, back in JAPANESE_DAYS_BACK.items() if back > 0), key=len, reverse=True)
)
_JAPANESE_DAY_WORDS: Final = "|".join(sorted(JAPANESE_DAYS_BACK, key=len, reverse=True))
# Japanese usually leaves the space out, and hardly a name starts with 昨日 or 一昨日, so
# those two kanji are read glued to the next word too, but only opening the message.
_GLUED_AT_START: Final = "一昨日|昨日"
_JAPANESE_RELATIVE: Final = re.compile(
    rf"(?<![{_KANA_OR_KANJI}])"
    rf"(?:(?P<before>{_JAPANESE_DAYS_AGO})の|(?P<words>{_JAPANESE_DAY_WORDS})(?![{_KANA_OR_KANJI}])、?"
    rf"|^(?P<glued>{_GLUED_AT_START}))"
)
MAX_DAY: Final = 31
MONTHS_IN_YEAR: Final = 12
A_LEAP_YEAR: Final = 2024  # has every day any month can have, 29 Feb included
NEAREST_YEARS: Final = (-1, 0, 1)
NEAREST_MONTHS: Final = (-1, 0, 1)


@dataclass(frozen=True)
class SaidDate:
    """A date as the message wrote it, and where. Missing parts come from today in on()."""

    start: int
    end: int
    day: int | None = None
    month: int | None = None
    year: int | None = None
    days_back: int | None = None  # kemarin, hari ini, 昨日

    def on(self, today: date) -> date | None:
        """The day meant, nearest to today; None for a day no month has (31 Feb)."""
        if self.days_back is not None:
            return today - timedelta(days=self.days_back)
        if self.day is None:
            return None
        if self.month is None:
            return _nearest(_days_in_nearby_months(self.day, today), today)
        if self.year is not None:
            return _within_bounds(_valid_date(self.year, self.month, self.day))
        nearby = [_valid_date(today.year + step, self.month, self.day) for step in NEAREST_YEARS]
        return _nearest(nearby, today)


def _valid_date(year: int, month: int, day: int) -> date | None:
    try:
        return date(year, month, day)
    except ValueError:
        return None


def _within_bounds(day: date | None) -> date | None:
    """None for a year Yosan doesn't keep (fields.py: FIRST_DAY, LAST_DAY): the draft then
    takes today, which the card shows to correct."""
    return day if day is not None and FIRST_DAY <= day <= LAST_DAY else None


def _days_in_nearby_months(day: int, today: date) -> list[date | None]:
    days: list[date | None] = []
    for step in NEAREST_MONTHS:
        month_index = today.year * MONTHS_IN_YEAR + today.month - 1 + step
        year, month_offset = divmod(month_index, MONTHS_IN_YEAR)
        days.append(_valid_date(year, month_offset + 1, day))
    return days


def _nearest(days: list[date | None], today: date) -> date | None:
    real = [day for day in days if day is not None]
    return min(real, key=lambda day: abs(day - today)) if real else None


def _month_of(text: str) -> int:
    return MONTHS[text] if text in MONTHS else int(text)


def _from_match(match: re.Match[str]) -> SaidDate | None:
    """A day-and-month match, or None if the numbers can't be a date anywhere."""
    groups = match.groupdict()
    day = int(groups["day"])
    month = _month_of(groups["month"]) if groups.get("month") else None
    year = int(groups["year"]) if groups.get("year") else None
    is_possible_month = month is None or 1 <= month <= MONTHS_IN_YEAR
    if not (1 <= day <= MAX_DAY and is_possible_month):
        return None
    # Only a day no such month ever has (31 Feb, 31 Apr) is refused here.
    if month is not None and _valid_date(year or A_LEAP_YEAR, month, day) is None:
        return None
    return SaidDate(match.start(), match.end(), day, month, year)


def find_date(cleaned: str) -> SaidDate | None:
    """The first date the message writes, in the most specific form found; None for none."""
    for pattern in (_NAMED, _DIGITS_WITH_LABEL, _DIGITS_WITH_YEAR, _DAY_ALONE):
        match = pattern.search(cleaned)
        if match is not None:
            return _from_match(match)
    return _day_word(cleaned)


def _day_word(cleaned: str) -> SaidDate | None:
    """A day word ("kemarin", 昨日), or None for none."""
    relative = _RELATIVE.search(cleaned)
    if relative is not None:
        words = " ".join(relative["words"].split())
        return SaidDate(relative.start(), relative.end(), days_back=DAYS_BACK[words])
    japanese = _JAPANESE_RELATIVE.search(cleaned)
    if japanese is None:
        return None
    word = japanese["before"] or japanese["words"] or japanese["glued"]
    return SaidDate(japanese.start(), japanese.end(), days_back=JAPANESE_DAYS_BACK[word])
