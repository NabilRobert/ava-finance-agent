"""Writes a plain question's answer from the figures code found (D125): no model.

Pure: the figures come in (ask/plain_answer.py finds them, with the entries tool's own
search), the sentence goes out. Rupiah and yen are never added together: each currency
gets its own amount, as the entries tool keeps them. A list of entries is written as the
entries table's marker, which the caller fills in with real citations (answer_tables.py),
so the grounding check sees what the agent's answers would show.
"""

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field

from ava.ask.answer_tables import TABLE_MARKER, money
from ava.ask.how_many import how_many
from ava.ask.plain_lines import LINES, PlainLines
from ava.ask.plain_periods import Period
from ava.ask.plain_reader import PlainQuestion
from ava.metadata.vocabulary import EntryDirection

# The order currencies are listed in: the home currencies first, as the pages list them.
CURRENCY_ORDER = ("IDR", "JPY")
RANGE_DASH = "\u2013"  # an en dash between two dates, as dates are written


@dataclass(frozen=True)
class Found:
    """What the search found for the period: totals per direction and currency, the same
    per category, how many entries they cover, and the rows to list (biggest first)."""

    totals: Mapping[str, Mapping[str, int]]
    category_totals: Mapping[str, Mapping[str, Mapping[str, int]]]
    entry_count: int
    rows: Sequence[Mapping[str, object]] = ()
    # Income less spending per currency with income noted (D122); for "left" only.
    left: Mapping[str, int] = field(default_factory=dict[str, int])
    no_income: Sequence[str] = ()  # currencies with spending but no income noted
    # Entries in two currencies or more: the biggest are each one's own, listed apart.
    is_in_each_currency: bool = False


def period_text(period: Period, language: str) -> str:
    """The dates as the reply writes them: "1 to 27 Desember 2026" (an en dash, not "to"),
    "27 December 2026", "2026年12月1日〜27日"."""
    lines = LINES[language]
    first, last = period.first, period.last
    if language == "ja":
        return _japanese_period(period)
    last_text = f"{last.day} {lines.months[last.month - 1]} {last.year}"
    if first == last:
        return last_text
    if (first.year, first.month) == (last.year, last.month):
        return f"{first.day}{RANGE_DASH}{last_text}"
    first_text = f"{first.day} {lines.months[first.month - 1]}"
    if first.year != last.year:
        first_text += f" {first.year}"
    return f"{first_text} {RANGE_DASH} {last_text}"


def _japanese_period(period: Period) -> str:
    first, last = period.first, period.last
    first_text = f"{first.year}年{first.month}月{first.day}日"
    if first == last:
        return first_text
    if first.year != last.year:
        return f"{first_text}〜{last.year}年{last.month}月{last.day}日"
    if first.month != last.month:
        return f"{first_text}〜{last.month}月{last.day}日"
    return f"{first_text}〜{last.day}日"


def in_currency_order(currencies: Iterable[str]) -> list[str]:
    """Rupiah first, then yen, then any other, so each answer lists them alike."""
    present = set(currencies)
    known = [currency for currency in CURRENCY_ORDER if currency in present]
    return known + sorted(present - set(known))


def amounts_text(per_currency: Mapping[str, int], lines: PlainLines) -> str:
    """ "Rp1.250.000 dan ¥3,000": each currency apart, never added together."""
    shown = [
        money(per_currency[currency], currency) for currency in in_currency_order(per_currency)
    ]
    return lines.amounts_joined.join(shown)


def _table_after(text: str, heading: str, found: Found) -> str:
    """The text, then a heading and the entries table, when there are rows to list."""
    if not found.rows:
        return text
    return f"{text}\n\n{heading}\n{TABLE_MARKER}"


def _total(question: PlainQuestion, found: Found, lines: PlainLines, period: str) -> str:
    direction = question.direction or EntryDirection.SPENDING
    per_currency = found.totals.get(direction, {})
    if not per_currency:
        empty = (
            lines.nothing_income if direction == EntryDirection.INCOME else lines.nothing_spending
        )
        return empty.format(period=period)
    line = lines.income_total if direction == EntryDirection.INCOME else lines.spending_total
    amounts = amounts_text(per_currency, lines)
    entries = how_many(found.entry_count, lines.entries)
    text = line.format(period=period, amounts=amounts, entries=entries)
    return _table_after(text, lines.examples, found)


def _category(question: PlainQuestion, found: Found, lines: PlainLines, period: str) -> str:
    """One category's total; its side from the question, else from its own entries."""
    category = question.category or ""
    sides = [question.direction] if question.direction else [*found.totals]
    sentences: list[str] = []
    for side in sides:
        per_currency = found.totals.get(side, {})
        if not per_currency:
            continue
        line = lines.category_income if side == EntryDirection.INCOME else lines.category_spending
        amounts = amounts_text(per_currency, lines)
        entries = how_many(found.entry_count, lines.entries)
        sentences.append(
            line.format(category=category, period=period, amounts=amounts, entries=entries)
        )
    if not sentences:
        return lines.nothing_category.format(category=category, period=period)
    return _table_after(" ".join(sentences), lines.examples, found)


def _categories(question: PlainQuestion, found: Found, lines: PlainLines, period: str) -> str:
    direction = question.direction or EntryDirection.SPENDING
    per_currency = found.category_totals.get(direction, {})
    if not per_currency:
        empty = (
            lines.nothing_income if direction == EntryDirection.INCOME else lines.nothing_spending
        )
        return empty.format(period=period)
    heading = (
        lines.categories_income if direction == EntryDirection.INCOME else lines.categories_spending
    )
    rows = [heading.format(period=period)]
    for currency in in_currency_order(per_currency):
        for category, total in per_currency[currency].items():
            rows.append(f"- {category}: {money(total, currency)}")
    return _table_after("\n".join(rows), lines.examples, found)


def _biggest(question: PlainQuestion, found: Found, lines: PlainLines, period: str) -> str:
    is_income = question.direction == EntryDirection.INCOME
    if not found.rows:
        return (lines.nothing_income if is_income else lines.nothing_spending).format(period=period)
    if question.count == 1:
        heading = lines.biggest_one_income if is_income else lines.biggest_one
    else:
        heading = lines.biggest_many_income if is_income else lines.biggest_many
    text = heading.format(period=period, count=question.count)
    if found.is_in_each_currency:  # the heading's colon gives way to "in each currency:"
        text = text[:-1] + lines.in_each_currency
    return f"{text}\n{TABLE_MARKER}"


def _left(found: Found, lines: PlainLines, period: str) -> str:
    """Per currency: what is left, or that spending passed income, or that no income is
    noted. With nothing noted at all, that sentence alone."""
    income = found.totals.get(EntryDirection.INCOME, {})
    spending = found.totals.get(EntryDirection.SPENDING, {})
    sentences: list[str] = []
    for currency in in_currency_order(found.left):
        left = found.left[currency]
        line = lines.left if left >= 0 else lines.left_below_zero
        sentences.append(
            line.format(
                period=period,
                amount=money(abs(left), currency),
                income=money(income.get(currency, 0), currency),
                spending=money(spending.get(currency, 0), currency),
            )
        )
    for currency in found.no_income:
        shown = money(spending.get(currency, 0), currency)
        sentences.append(
            lines.left_no_income.format(period=period, currency=currency, spending=shown)
        )
    if not sentences:
        return lines.nothing_at_all.format(period=period)
    return "\n\n".join(sentences)


def write_answer(question: PlainQuestion, found: Found, language: str) -> str:
    """The answer, in the question's language; the entries table's marker where rows go."""
    lines = LINES[language]
    period = period_text(question.period, language)
    match question.shape:
        case "total":
            return _total(question, found, lines, period)
        case "category":
            return _category(question, found, lines, period)
        case "categories":
            return _categories(question, found, lines, period)
        case "biggest":
            return _biggest(question, found, lines, period)
        case "left":
            return _left(found, lines, period)
