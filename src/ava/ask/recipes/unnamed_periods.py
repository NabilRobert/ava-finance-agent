"""Which period a question means when it names none (D155, decided 2026-12-29).

This month, for every kind of question, and Yosan never asks which period. The one
exception is "kapan terakhir …" / "when did I last …", which looks at every date: the last
time may be months ago. "This month" is the person's own month: `today` is their date in
their zone (ava/request/owners.py: owner_today), as every Ask answer reads it.

The answer names the period it used and offers every date as a follow-up that changes only
the period. Nothing this month but something earlier is said in words, never as 0. Both are
for the reading piece that picks a recipe's period.
"""

from datetime import date
from typing import Final, Literal

from ava.ask.plain_periods import Period, period_of_word
from ava.ask.plain_words import PeriodWord

type QuestionKind = Literal[
    "named_total",  # "berapa kopi?"
    "spending_total",  # "berapa pengeluaranku?"
    "category_total",  # "gw abis brp buat makan"
    "biggest",  # "what's my biggest expense"
    "list",  # "list my grab rides"
    "last_time",  # "kapan terakhir beli bensin"
]

PERIOD_WHEN_NONE_NAMED: Final[PeriodWord] = "this_month"
EVERY_DATE_KINDS: Final[frozenset[QuestionKind]] = frozenset({"last_time"})


def period_when_none_named(kind: QuestionKind, today: date) -> Period | None:
    """The period a question of this kind means when it names none; None: every date."""
    if kind in EVERY_DATE_KINDS:
        return None
    return period_of_word(PERIOD_WHEN_NONE_NAMED, today)
