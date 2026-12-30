"""Reads a question comparing two periods (D155): "bensin bulan ini vs bulan lalu".

It is a total, the same one for two periods: the same name, category and side. The two
periods are each one period word or month (with its year), of the same unit (two months,
two weeks), apart, with a comparing word or "sama"/"and" between them; or the period
compared with comes first, right after the comparing word ("dibanding bulan lalu, kopi
bulan ini"); or only it is said ("kopi naik dari bulan lalu"), and the other is this one
(this month for last month); or only this one is said beside a word that it rose, with
nothing named to compare with ("kopi bulan ini naik ga", "did coffee go up this month"), and
the other is the one before. Fillers alone between the periods join them in a question that
compares ("banyakan minggu ini apa minggu lalu"). A comparing word ("vs", "dibanding",
"than", "naik") is a changer to every other reader; here it is read only in that place,
after recipes/compare_pieces.py has read the tails and links around it. A running month,
week or year is compared with the same days of the other, and the answer says so ("hari
yang sama"): this month to the 15th against 1 to 15 November, Monday and Tuesday against
last Monday and Tuesday, 1 January to 1 March against the same dates last year. Days are
compared whole: an entry holds a date, not a time.

What else is asked (the biggest, how many times, a list), a subject left unsaid ("bulan
ini vs bulan lalu"), any other changer, or periods that overlap: no reading, so the AI
answers.
"""

from calendar import monthrange
from collections.abc import Sequence
from dataclasses import replace
from datetime import date, timedelta
from typing import Final, Literal

from ava.ask.plain_periods import Period
from ava.ask.plain_reader import period_of_tokens
from ava.ask.plain_tokens import Role, Token, pieces_of
from ava.ask.recipes.checks import passes_checks
from ava.ask.recipes.compare_pieces import (
    comparison_pieces,
    has_rise_out_of_place,
    is_mark,
    is_only_rising,
)
from ava.ask.recipes.reading import (
    PERIOD_ROLES,
    Reading,
    RecipeAsked,
    is_readable,
    parts_of,
    reading_of,
)
from ava.ask.recipes.reading_names import names_of
from ava.ask.recipes.reading_words import recipe_lexicon

type Unit = Literal["day", "week", "month", "year"]

UNIT_OF_WORD: Final[dict[str, Unit]] = {
    "today": "day", "yesterday": "day", "this_week": "week", "last_week": "week",
    "this_month": "month", "last_month": "month", "this_year": "year", "last_year": "year",
}  # fmt: skip
# What a comparison asks is a total: a word asking anything else isn't read here.
OTHER_ASKING: Final[frozenset[Role]] = frozenset({"asks_last", "asks_when", "asks_count", "list"})
# The period said alone, and the one it is compared with: "naik dari bulan lalu" is this
# month against last month.
IMPLIED_FIRST: Final[dict[str, str]] = {
    "last_month": "this_month", "last_week": "this_week",
    "last_year": "this_year", "yesterday": "today",
}  # fmt: skip
# This period said alone beside a rise, and the one before it: "naik bulan ini".
IMPLIED_BEFORE: Final[dict[str, str]] = {
    "this_month": "last_month", "this_week": "last_week",
    "this_year": "last_year", "today": "yesterday",
}  # fmt: skip

type Split = tuple[list[Token], list[Token], list[Token]]


def _unit(tokens: Sequence[Token]) -> Unit | None:
    first = tokens[0]
    if first.role == "month":
        return "month"
    if first.role == "year":
        return "year"
    return UNIT_OF_WORD.get(str(first.value))


def _blocks(pieces: Sequence[Token]) -> list[list[int]]:
    """Where the periods are: each run of period pieces side by side is one."""
    blocks: list[list[int]] = []
    for at, piece in enumerate(pieces):
        if piece.role not in PERIOD_ROLES:
            continue
        if blocks and blocks[-1][-1] == at - 1:
            blocks[-1].append(at)
        else:
            blocks.append([at])
    return blocks


def _is_after_mark(pieces: Sequence[Token], block: Sequence[int]) -> bool:
    return block[0] > 0 and is_mark(pieces[block[0] - 1])


def _kept(pieces: Sequence[Token], other: Sequence[int], between: range) -> list[Token]:
    """The pieces read as the total: the compared period, the comparing marks and the
    joiners between the two periods left out."""
    return [
        piece
        for at, piece in enumerate(pieces)
        if at not in other and not is_mark(piece)
        and not (at in between and piece.role == "joiner")
    ]  # fmt: skip


def _split_one(pieces: Sequence[Token], block: Sequence[int], is_rising: bool) -> Split | None:
    """A lone period after the comparing word that names it the base ("dari", "vs"): the
    other is the one it implies. A lone this period, in a question that only says it rose:
    the other is the one before it. "Naik bulan lalu" asks about last month itself."""
    if len(block) != 1:
        return None
    said = pieces[block[0]]
    before = IMPLIED_BEFORE.get(str(said.value))
    if is_rising and said.role == "period" and before is not None:
        return [said], [Token("period", before)], _kept(pieces, (), range(0))
    implied = IMPLIED_FIRST.get(str(said.value))
    if is_rising or implied is None or not _is_after_mark(pieces, block):
        return None
    first = Token("period", implied)
    kept = _kept(pieces, block, range(0))
    return [first], [said], [*kept, first]


def _is_joined(pieces: Sequence[Token], between: range) -> bool:
    """A comparing word or joiner between the periods, or only fillers in a question that
    compares ("minggu ini apa minggu lalu")."""
    if any(is_mark(pieces[at]) or pieces[at].role == "joiner" for at in between):
        return True
    has_mark = any(is_mark(piece) for piece in pieces)
    return has_mark and len(between) > 0 and all(pieces[at].role == "filler" for at in between)


def _split(pieces: Sequence[Token], is_rising: bool) -> Split | None:
    """The first period's tokens, the second's, and the pieces left to read as a total (the
    first period's kept); None unless the periods are compared as the docstring says."""
    blocks = _blocks(pieces)
    if len(blocks) == 1:
        return _split_one(pieces, blocks[0], is_rising)
    if len(blocks) != 2:
        return None
    first, second = blocks
    between = range(first[-1] + 1, second[0])
    if _is_joined(pieces, between):
        kept = _kept(pieces, second, between)
        return [pieces[at] for at in first], [pieces[at] for at in second], kept
    if _is_after_mark(pieces, first):
        kept = _kept(pieces, first, range(0))
        return [pieces[at] for at in second], [pieces[at] for at in first], kept
    return None


def _cut_to(period: Period, days: int) -> Period:
    return Period(period.first, min(period.first + timedelta(days=days - 1), period.last))


def _cut_to_date(period: Period, running_last: date) -> Period:
    """A year up to a running one's month and day: 29 February is the 28th in a year
    without it, so 1 March is never 2 March by a count of days."""
    year = period.first.year
    day = min(running_last.day, monthrange(year, running_last.month)[1])
    return Period(period.first, min(date(year, running_last.month, day), period.last))


def _cut_like(period: Period, running: Period, unit: Unit) -> Period:
    """The other period cut to the running one's days: a year's by date, a month's by its day
    numbers and a week's by its weekdays, which are a count of days from their first."""
    if unit == "year":
        return _cut_to_date(period, running.last)
    return _cut_to(period, (running.last - running.first).days + 1)


def same_days(
    first: Period, second: Period, today: date, unit: Unit
) -> tuple[Period, Period, bool] | None:
    """Both periods, the other cut to a running one's days, and whether it was; None if they
    overlap. Days are compared whole, as the module docstring says."""
    if not (first.last < second.first or second.last < first.first):
        return None
    if unit == "day":
        return first, second, False
    if first.last == today:
        cut = _cut_like(second, first, unit)
        return first, cut, cut != second
    if second.last == today:
        cut = _cut_like(first, second, unit)
        return cut, second, cut != first
    return first, second, False


def total_of(kept: Sequence[Token], asked: RecipeAsked) -> Reading | None:
    """The total the kept pieces ask, with the reader's own rules and checks: a comparison's
    over its first period, a share's part, an average's sum (reading_ratio.py)."""
    names = names_of(kept)
    if names is None:
        return None
    parts = parts_of(kept, names)
    if not is_readable(parts, kept, asked) or parts.is_spending_or_belanja:
        return None
    if any(parts.roles[role] for role in OTHER_ASKING) or "biggest" in parts.measures:
        return None
    reading = reading_of(parts, "total", asked)
    return reading if reading is not None and passes_checks(kept, reading) else None


def read_comparison(question: str, asked: RecipeAsked) -> tuple[Reading, ...]:
    """The comparison's one reading, or none."""
    read = pieces_of(question, recipe_lexicon(asked.own_categories))
    pieces = comparison_pieces(read)
    # A rise out of place is another verb or part of a name: no comparison (bugs 218, 219).
    split = None if has_rise_out_of_place(read) else _split(pieces, is_only_rising(read))
    if split is None:
        return ()
    first_tokens, second_tokens, kept = split
    unit = _unit(first_tokens)
    if unit is None or unit != _unit(second_tokens):
        return ()
    reading = total_of(kept, asked)
    second = period_of_tokens(second_tokens, asked.today)
    if reading is None or reading.period is None or second is None:
        return ()
    if len(reading.names) > 1:
        return ()  # "kopi sm bensin": one joined total compares neither, so the AI answers
    periods = same_days(reading.period, second, asked.today, unit)
    if periods is None:
        return ()
    first, other, is_same_days = periods
    compared = replace(reading, asking="compare", period=first, compared_with=other)
    return (replace(compared, is_same_days=is_same_days),)
