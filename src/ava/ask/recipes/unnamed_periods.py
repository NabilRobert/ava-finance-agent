"""Which period a question means when it names none, per kind of question (D155).

Not settled: the user decides (asked 2026-12-29). Until then this is the spike's choice
(docs/spikes/question-blocks.md, "What fits only with an assumption"), written down once
here and nowhere else, so the decision changes one line. The counted line says the period
used on every answer (ask/recipes/counted.py), so an assumed one is never hidden.
"""

from collections.abc import Mapping
from datetime import date
from typing import Final, Literal

from ava.ask.plain_periods import Period, period_of_word

type QuestionKind = Literal[
    "named_total",  # "berapa kopi?"
    "spending_total",  # "berapa pengeluaranku?"
    "category_total",  # "gw abis brp buat makan"
    "biggest",  # "what's my biggest expense"
    "last_time",  # "kapan terakhir beli bensin"
]
type UnnamedPeriod = Literal["every_date", "this_month"]

PERIOD_WHEN_NONE_NAMED: Final[Mapping[QuestionKind, UnnamedPeriod]] = {
    "named_total": "every_date",
    "spending_total": "this_month",
    "category_total": "this_month",
    "biggest": "this_month",
    "last_time": "every_date",
}


def period_when_none_named(kind: QuestionKind, today: date) -> Period | None:
    """The period a question of this kind means when it names none; None: every date."""
    if PERIOD_WHEN_NONE_NAMED[kind] == "every_date":
        return None
    return period_of_word("this_month", today)
