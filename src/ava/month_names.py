"""Short month names per language: the one list for every place Yosan writes a day as text.

The entries table in answers (ava/ask/answer_tables.py), the sheet's update time
(ava/sheet/render/words.py) and the bot's lines (bot/lines_*.py) all read it, so a day is
written the same way everywhere. It lives in ava because bot may import ava, not the other way
round. Japanese writes a month as its number ("12月"), so its names are numbers.
"""

from typing import Final, Literal

type MonthLanguage = Literal["id", "en", "ja"]
type TwelveMonths = tuple[str, str, str, str, str, str, str, str, str, str, str, str]

SHORT_MONTHS: Final[dict[MonthLanguage, TwelveMonths]] = {
    "id": ("Jan", "Feb", "Mar", "Apr", "Mei", "Jun", "Jul", "Agu", "Sep", "Okt", "Nov", "Des"),
    "en": ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"),
    "ja": ("1", "2", "3", "4", "5", "6", "7", "8", "9", "10", "11", "12"),
}
# The languages an entries table writes months in (ava/ask/answer_tables.py: table_months).
TABLE_LANGUAGES: Final[tuple[MonthLanguage, ...]] = ("id", "en")


def table_month_number(name: str) -> int | None:
    """A table's month name, in either of its languages, as a number; None for any other
    word. Both are read: an answer cached before tables wrote Indonesian months says "Dec"."""
    for language in TABLE_LANGUAGES:
        if name in SHORT_MONTHS[language]:
            return SHORT_MONTHS[language].index(name) + 1
    return None
