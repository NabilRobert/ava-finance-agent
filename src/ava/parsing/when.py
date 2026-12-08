"""Takes the date and time of day out of a message before its amounts are read.

"tgl 16 dec" and "jam 19.30" hold numbers that must never be read as money, so the parser
(message.py) reads them first (dates.py, times.py) and reads the amounts in what is left.
"""

from ava.parsing.dates import SaidDate, find_date
from ava.parsing.times import SaidTime, find_time


def _cut(cleaned: str, start: int, end: int) -> str:
    return " ".join(f"{cleaned[:start]} {cleaned[end:]}".split())


def take_out_when(cleaned: str) -> tuple[str, SaidDate | None, SaidTime | None]:
    """The message without its date and time of day, and the two as written."""
    said_date = find_date(cleaned)
    if said_date is not None:
        cleaned = _cut(cleaned, said_date.start, said_date.end)
    said_time = find_time(cleaned)
    if said_time is not None:
        cleaned = _cut(cleaned, said_time.start, said_time.end)
    return cleaned, said_date, said_time
