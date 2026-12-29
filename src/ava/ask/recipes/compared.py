"""Writes a comparison of two periods' totals (D155): pure, no model.

"1-30 Desember 2026, pengeluaran untuk "kopi": Rp87.000. 1-30 November 2026: Rp25.000.
Jadi 1-30 Desember 2026: Rp62.000 lebih banyak." Both totals first, each currency apart,
then the difference in words, per currency, never added across currencies. A period cut to
a running one's days says so ("hari yang sama"). The difference is code's own arithmetic on
the two totals it found, so answer.py notes it as a figure the answer may state, as D122's
left-over is.
"""

from collections.abc import Hashable, Mapping, Sequence
from dataclasses import dataclass
from typing import Final

from ava.ask.answer_tables import money
from ava.ask.plain_lines import LINES as PLAIN_LINES
from ava.ask.plain_replies import CURRENCY_ORDER, amounts_text, period_text
from ava.ask.recipes.reading import Reading
from ava.entries.search import EntrySearch


@dataclass(frozen=True)
class ComparedLines:
    both: str  # {first}, {subject}, {first_amounts}, {second}, {same_days}, {second_amounts}
    nothing: str  # a period with nothing noted, in place of its amounts
    same_days: str
    more: str  # {difference}
    less: str  # {difference}
    same: str
    so: str  # {first}, {differences}
    joined: str  # between two currencies' differences


LINES: Final[dict[str, ComparedLines]] = {
    "id": ComparedLines(
        both="{first}, {subject}: {first_amounts}. {second}{same_days}: {second_amounts}.",
        nothing="belum ada yang dicatat",
        same_days=" (hari yang sama)",
        more="{difference} lebih banyak",
        less="{difference} lebih sedikit",
        same="sama",
        so="Jadi {first}: {differences}.",
        joined=" dan ",
    ),
    "en": ComparedLines(
        both="{first}, {subject}: {first_amounts}. {second}{same_days}: {second_amounts}.",
        nothing="nothing noted",
        same_days=" (the same days)",
        more="{difference} more",
        less="{difference} less",
        same="the same",
        so="So {first}: {differences}.",
        joined=" and ",
    ),
}


def changes[Key: Hashable](
    first: Mapping[Key, int], second: Mapping[Key, int], keys: Sequence[Key]
) -> dict[Key, int]:
    """The first totals less the second, for each key, in the keys' order; a key one side
    lacks counts as nothing there. The comparing block: keyed by currency here, and by
    category and currency for a change per category."""
    return {key: first.get(key, 0) - second.get(key, 0) for key in keys}


def differences(reading: Reading, first: EntrySearch, second: EntrySearch) -> dict[str, int]:
    """The first period's total less the second's, per currency either period holds."""
    ours = first.totals.get(reading.side, {})
    theirs = second.totals.get(reading.side, {})
    return changes(ours, theirs, sorted({*ours, *theirs}, key=_currency_order))


def _currency_order(currency: str) -> tuple[int, str]:
    known = currency in CURRENCY_ORDER
    return (CURRENCY_ORDER.index(currency) if known else len(CURRENCY_ORDER), currency)


def _difference_text(currency: str, difference: int, lines: ComparedLines) -> str:
    if difference > 0:
        return lines.more.format(difference=money(difference, currency))
    if difference < 0:
        return lines.less.format(difference=money(-difference, currency))
    return lines.same


def _amounts(totals: Mapping[str, int], lines: ComparedLines, language: str) -> str:
    return amounts_text(totals, PLAIN_LINES[language]) if totals else lines.nothing


def write_comparison(
    reading: Reading, first: EntrySearch, second: EntrySearch, subject: str, language: str
) -> str:
    """Both totals, then the difference in words."""
    assert reading.period is not None and reading.compared_with is not None  # reading_compare
    lines = LINES[language]
    first_when = period_text(reading.period, language)
    text = lines.both.format(
        first=first_when,
        subject=subject,
        first_amounts=_amounts(first.totals.get(reading.side, {}), lines, language),
        second=period_text(reading.compared_with, language),
        same_days=lines.same_days if reading.is_same_days else "",
        second_amounts=_amounts(second.totals.get(reading.side, {}), lines, language),
    )
    found = differences(reading, first, second)
    said = [_difference_text(currency, amount, lines) for currency, amount in found.items()]
    if not said:
        said = [lines.same]
    return f"{text} {lines.so.format(first=first_when, differences=lines.joined.join(said))}"
