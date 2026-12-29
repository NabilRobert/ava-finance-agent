"""Writes a comparison of two periods' totals (D155): pure, no model.

"1-30 Desember 2026, pengeluaran untuk "kopi": Rp87.000. 1-30 November 2026: Rp25.000.
Jadi 1-30 Desember 2026: Rp62.000 lebih banyak." Both totals first, each currency apart,
then the difference in words, per currency, never added across currencies. A period cut to
a running one's days says so ("hari yang sama"). The difference is code's own arithmetic on
the two totals it found, so answer.py notes it as a figure the answer may state, as D122's
left-over is.

A currency only one period holds has no difference: nothing noted is not Rp0, so the answer
says there is nothing to compare it with yet, and with nothing in either period says only
that, never "sama". When one period is empty after the same-days cut, it names those dates:
the rest of that month may hold entries, so "nothing to compare" alone misleads.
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
    nothing_to_compare: str  # no currency is in both periods
    nothing_on_same_days: str  # {period}: the one left empty by the same-days cut
    one_sided: str  # {currencies}: those only one period holds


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
        nothing_to_compare="Jadi belum ada yang bisa dibandingkan.",
        nothing_on_same_days=(
            "Pada {period} belum ada yang dicatat, jadi belum ada pembanding untuk tanggal "
            "yang sama."
        ),
        one_sided="Untuk {currencies}, belum ada pembanding.",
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
        nothing_to_compare="So there is nothing to compare yet.",
        nothing_on_same_days=(
            "Nothing was noted on {period}, so there is nothing to compare the same days with yet."
        ),
        one_sided="For {currencies}, there is nothing to compare with yet.",
    ),
}


def changes[Key: Hashable](
    first: Mapping[Key, int], second: Mapping[Key, int], keys: Sequence[Key]
) -> dict[Key, int]:
    """The first totals less the second, for each key, in the keys' order; a key one side
    lacks counts as nothing there. The comparing block: keyed by currency here, and by
    category and currency for a change per category."""
    return {key: first.get(key, 0) - second.get(key, 0) for key in keys}


def _currencies(
    reading: Reading, first: EntrySearch, second: EntrySearch
) -> tuple[list[str], list[str]]:
    """The currencies both periods hold, and those only one does, each in order."""
    ours = first.totals.get(reading.side, {})
    theirs = second.totals.get(reading.side, {})
    both = sorted(ours.keys() & theirs.keys(), key=_currency_order)
    one_sided = sorted(ours.keys() ^ theirs.keys(), key=_currency_order)
    return both, one_sided


def differences(reading: Reading, first: EntrySearch, second: EntrySearch) -> dict[str, int]:
    """The first period's total less the second's, per currency both periods hold."""
    both, _ = _currencies(reading, first, second)
    ours = first.totals.get(reading.side, {})
    return changes(ours, second.totals.get(reading.side, {}), both)


def _sign(currency: str) -> str:
    """ "Rp" or "¥": money()'s own way of writing it, with no amount."""
    return money(0, currency).removesuffix("0")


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


def _nothing_to_compare(
    reading: Reading, first: EntrySearch, second: EntrySearch, language: str
) -> str:
    """Why there is no difference: the empty period's dates when the same-days cut left one
    period empty, else that nothing can be compared."""
    assert reading.period is not None and reading.compared_with is not None  # reading_compare
    lines = LINES[language]
    has_first = bool(first.totals.get(reading.side))
    has_second = bool(second.totals.get(reading.side))
    if not reading.is_same_days or has_first == has_second:
        return lines.nothing_to_compare
    empty = reading.compared_with if has_first else reading.period
    return lines.nothing_on_same_days.format(period=period_text(empty, language))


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
    if not found:
        return f"{text} {_nothing_to_compare(reading, first, second, language)}"
    said = [_difference_text(currency, amount, lines) for currency, amount in found.items()]
    text = f"{text} {lines.so.format(first=first_when, differences=lines.joined.join(said))}"
    _, one_sided = _currencies(reading, first, second)
    if one_sided:
        signs = lines.joined.join(_sign(currency) for currency in one_sided)
        text = f"{text} {lines.one_sided.format(currencies=signs)}"
    return text
