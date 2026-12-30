"""Answers "kenapa aku boros?" and its family (D155): where this month's money went.

Pure figures, no model, read by reading_where.py: this month up to today against the same
days last month (the comparing block, compared.py), then the categories that rose most, each
with its biggest entries. Categories rank within each currency only (bug 212). It says
where the money went, never why, and never calls anyone boros; a closing line says so. With
nothing noted on those days last month, it shows only where the money went, the biggest
categories, and says it has nothing to compare with on those dates.

Every figure is one a search found or code's own difference of two found totals, noted as
the entries tool notes them (answer.py: _note), so the tie check holds the answer to them.
"""

from dataclasses import dataclass
from datetime import date
from typing import Final

from sqlalchemy.ext.asyncio import AsyncConnection

from ava.ask.answer_tables import TABLE_MARKER, fill_table, money
from ava.ask.plain_lines import LINES as PLAIN_LINES
from ava.ask.plain_periods import Period, period_of_word
from ava.ask.plain_replies import amounts_text, period_text
from ava.ask.recipes.compared import changes, write_comparison
from ava.ask.recipes.counted import counted_line
from ava.ask.recipes.reading import Reading
from ava.ask.recipes.reading_compare import same_days
from ava.ask.recipes.run import Counted, run_recipe
from ava.ask.recipes.where_went_lines import LINES, WhereLines
from ava.entries.biggest_by_currency import find_biggest_in_each_currency
from ava.entries.search import EntryQuery, EntrySearch
from ava.metadata.records import Owner
from ava.metadata.vocabulary import EntryDirection

MOST_CATEGORIES: Final = 3  # the categories shown, in each currency
ENTRIES_PER_CATEGORY: Final = 2  # each category's biggest entries cited under it
SPENDING: Final = EntryDirection.SPENDING


@dataclass(frozen=True)
class CategoryChange:
    """One category's spending in one currency, this month and the same days before."""

    category: str
    currency: str
    now: int
    before: int

    @property
    def rise(self) -> int:
        return self.now - self.before


@dataclass(frozen=True)
class WhereWent:
    """What was found: both periods' totals, the categories shown, and their entries."""

    reading: Reading
    now: Counted
    before: Counted
    shown: tuple[CategoryChange, ...]
    entries: tuple[EntrySearch, ...]  # each shown category's biggest, in the same order

    @property
    def has_earlier(self) -> bool:
        return self.before.found.entry_count > 0

    def stated_differences(self) -> list[int]:
        """The differences the answer states, code's own arithmetic, for the tie check."""
        rises = [abs(change.rise) for change in self.shown] if self.has_earlier else []
        totals = changes(_totals(self.now), _totals(self.before), sorted(_totals(self.now)))
        return [*rises, *(abs(difference) for difference in totals.values())]


def _totals(counted: Counted) -> dict[str, int]:
    return counted.found.totals.get(SPENDING, {})


def _reading(today: date) -> Reading | None:
    """This month up to today against the same days of last month."""
    periods = same_days(
        period_of_word("this_month", today), period_of_word("last_month", today), today, "month"
    )
    if periods is None:
        return None
    first, other, is_same_days = periods
    return Reading("compare", SPENDING, first, compared_with=other, is_same_days=is_same_days)


def _shown(now: EntrySearch, before: EntrySearch) -> tuple[CategoryChange, ...]:
    """Per currency, the categories that rose most; with nothing before, or nothing rising,
    the biggest (the sums come biggest first)."""
    ours = now.category_totals.get(SPENDING, {})
    theirs = before.category_totals.get(SPENDING, {})
    shown: list[CategoryChange] = []
    for currency, per_category in ours.items():
        earlier = theirs.get(currency, {})
        found = [
            CategoryChange(category, currency, amount, earlier.get(category, 0))
            for category, amount in per_category.items()
        ]
        rose = sorted((each for each in found if each.rise > 0), key=lambda each: -each.rise)
        shown.extend((rose if rose and before.entry_count else found)[:MOST_CATEGORIES])
    return tuple(shown)


async def _biggest_of(
    connection: AsyncConnection, owner: Owner, period: Period, change: CategoryChange
) -> EntrySearch:
    """The category's biggest entries this month, in the change's currency only."""
    query = EntryQuery(
        date_from=period.first, date_to=period.last, category=change.category,
        direction=SPENDING, biggest_first=True,
    )  # fmt: skip
    found = await find_biggest_in_each_currency(connection, owner, query, ENTRIES_PER_CATEGORY)
    rows = [row for row in found.rows if row.get("currency") == change.currency]
    return EntrySearch(rows=rows, entry_count=len(rows))


async def find_where_went(
    connection: AsyncConnection, owner: Owner, today: date
) -> WhereWent | None:
    """What this month's spending found; None when nothing was spent (the AI answers)."""
    reading = _reading(today)
    other = None if reading is None else reading.second_total()
    if reading is None or other is None:
        return None
    now = await run_recipe(connection, owner, reading.recipe())
    if now.found.entry_count == 0:
        return None
    before = await run_recipe(connection, owner, other.recipe())
    shown = _shown(now.found, before.found)
    assert reading.period is not None  # _reading gives one
    entries = [await _biggest_of(connection, owner, reading.period, each) for each in shown]
    return WhereWent(reading, now, before, shown, tuple(entries))


def _category_line(change: CategoryChange, has_earlier: bool, lines: WhereLines) -> str:
    now = money(change.now, change.currency)
    if not has_earlier:
        return lines.category.format(category=change.category, now=now)
    if change.before == 0:
        return lines.category_new.format(category=change.category, now=now)
    before, rise = money(change.before, change.currency), money(abs(change.rise), change.currency)
    line = lines.category_rose if change.rise > 0 else lines.category_fell
    return line.format(category=change.category, now=now, rise=rise, before=before)


def _categories(found: WhereWent, language: str, today: date) -> list[str]:
    lines = LINES[language]
    rose = found.has_earlier and any(change.rise > 0 for change in found.shown)
    heading = lines.rose_most if rose else lines.biggest
    blocks = [heading]
    for change, entries in zip(found.shown, found.entries, strict=True):
        line = _category_line(change, found.has_earlier, lines)
        table = fill_table(TABLE_MARKER, entries.rows, today, language) if entries.rows else ""
        blocks.append(f"{line}\n{table}" if table else line)
    return blocks


def _headline(found: WhereWent, lines: WhereLines, language: str) -> str:
    reading = found.reading
    if found.has_earlier:
        return write_comparison(
            reading, found.now.found, found.before.found, lines.spending, language
        )
    assert reading.period is not None and reading.compared_with is not None  # _reading
    amounts = amounts_text(_totals(found.now), PLAIN_LINES[language])
    return lines.no_earlier.format(
        first=period_text(reading.period, language),
        amounts=amounts,
        second=period_text(reading.compared_with, language),
        same_days=lines.same_days if reading.is_same_days else "",
    )


def write_where_went(found: WhereWent, language: str, today: date) -> str:
    """The answer, its entries cited under each category."""
    lines = LINES[language]
    headline = _headline(found, lines, language)
    paragraphs = [
        headline[:1].upper() + headline[1:],
        *_categories(found, language, today),
        lines.not_why,
        counted_line(found.now, language),
    ]
    if found.has_earlier:
        paragraphs = [*paragraphs, counted_line(found.before, language)]
    return "\n\n".join(paragraphs)
