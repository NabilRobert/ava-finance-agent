"""The dates a plain question's period covers (D125), from the person's today.

Every period ends today at the latest: "this month" on 27 December is 1 to 27 December, and
the reply says so. A week starts on Monday. A month named alone is the latest one that has
begun ("November" in December is this year's; "Desember" in January is last year's). A
period that hasn't begun yet is no answer: the question goes on to the agent.
"""

import calendar
from dataclasses import dataclass
from datetime import date, timedelta

from ava.ask.plain_words import PeriodWord

DAYS_IN_WEEK = 7
MONTHS_IN_YEAR = 12


@dataclass(frozen=True)
class Period:
    first: date
    last: date  # inclusive; never after today


def _month(year: int, month: int, today: date) -> Period | None:
    first = date(year, month, 1)
    if first > today:
        return None
    last = date(year, month, calendar.monthrange(year, month)[1])
    return Period(first, min(last, today))


def _year(year: int, today: date) -> Period | None:
    if year > today.year:
        return None
    return Period(date(year, 1, 1), min(date(year, 12, 31), today))


def _last_month(today: date) -> Period:
    last = today.replace(day=1) - timedelta(days=1)
    return Period(last.replace(day=1), last)


def _week_before(monday: date) -> Period:
    return Period(monday - timedelta(days=DAYS_IN_WEEK), monday - timedelta(days=1))


def period_of_word(word: PeriodWord, today: date) -> Period:
    """The dates of "today", "last week", "this year" and the like."""
    monday = today - timedelta(days=today.weekday())
    yesterday = today - timedelta(days=1)
    periods: dict[PeriodWord, Period] = {
        "today": Period(today, today),
        "yesterday": Period(yesterday, yesterday),
        "this_week": Period(monday, today),
        "last_week": _week_before(monday),
        "this_month": Period(today.replace(day=1), today),
        "last_month": _last_month(today),
        "this_year": Period(date(today.year, 1, 1), today),
        "last_year": Period(date(today.year - 1, 1, 1), date(today.year - 1, 12, 31)),
    }
    return periods[word]


def period_of_month(month: int, year: int | None, today: date) -> Period | None:
    """A named month, of the year given or else the latest that has begun."""
    if not 1 <= month <= MONTHS_IN_YEAR:
        return None
    if year is not None:
        return _month(year, month, today)
    latest_year = today.year if month <= today.month else today.year - 1
    return _month(latest_year, month, today)


def period_of_year(year: int, today: date) -> Period | None:
    return _year(year, today)
