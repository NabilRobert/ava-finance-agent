"""Phrases for a rolling span: the last seven days, thirty days or a year up to today.

"In the last week" and "seminggu terakhir" mean the last seven days, not the calendar week
before this one, and no period reads that yet. Both code readers send a question holding
one of these to the AI: D125's plain reader (plain_reader.py: read_plain) and the recipe
reader, where each is a word that changes the meaning (recipes/reading_words.py). One list
for both. "minggu lalu", "last week" and "last month" stay the calendar ones.
"""

import re
from typing import Final

from ava.ask.plain_tokens import normalized

ROLLING_PERIODS: Final = (
    # Indonesian first. "hari terakhir" covers "7 hari terakhir", "30 hari terakhir".
    "seminggu terakhir", "sepekan terakhir", "minggu terakhir", "pekan terakhir",
    "seminggu belakangan", "seminggu ke belakang", "seminggu kebelakang", "seminggu yang lalu",
    "hari terakhir", "sebulan terakhir", "sebulan belakangan", "sebulan ke belakang",
    "sebulan yang lalu", "bulan terakhir", "setahun terakhir", "setahun belakangan",
    "tahun terakhir",
    # English. "past week" is already out of D125's periods (plain_words.py).
    "the last week", "the past week", "a week ago", "the last month", "the past month",
    "a month ago", "the last year", "the past year", "a year ago",
)  # fmt: skip
_ANY_ROLLING_PERIOD: Final = re.compile(
    r"(?<!\w)(?:" + "|".join(re.escape(phrase) for phrase in ROLLING_PERIODS) + r")(?!\w)"
)


def names_rolling_period(question: str) -> bool:
    """Whether the question names a rolling span, as whole words in any case."""
    return _ANY_ROLLING_PERIOD.search(" ".join(normalized(question).split())) is not None
