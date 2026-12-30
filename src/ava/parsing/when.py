"""Takes the date and time of day out of a message before its amounts are read.

"tgl 16 dec" and "jam 19.30" hold numbers that must never be read as money, so the parser
(message.py) reads them first (dates.py, times.py) and reads the amounts in what is left.
"""

from ava.parsing.dates import SaidDate, find_date
from ava.parsing.keywords import EVERY_WORDS
from ava.parsing.times import SaidTime, find_time


def _cut(cleaned: str, start: int, end: int) -> str:
    return " ".join(f"{cleaned[:start]} {cleaned[end:]}".split())


def _start_of_every_word(cleaned: str, date_start: int) -> int:
    """Where "tiap" or "setiap" right before the date starts; else the date's own start."""
    before = cleaned[:date_start].rstrip()
    words = before.split()
    if words and words[-1] in EVERY_WORDS:
        return len(before) - len(words[-1])
    return date_start


def take_out_when(cleaned: str) -> tuple[str, SaidDate | None, SaidTime | None]:
    """The message without its date and time of day, and the two as written."""
    said_date = find_date(cleaned)
    if said_date is not None:
        start = _start_of_every_word(cleaned, said_date.start)
        cleaned = _cut(cleaned, start, said_date.end)
        if start < said_date.start:
            said_date = None  # "tiap tgl 10" says how often, not when (bug 239)
    said_time = find_time(cleaned)
    if said_time is not None:
        cleaned = _cut(cleaned, said_time.start, said_time.end)
    return cleaned, said_date, said_time
