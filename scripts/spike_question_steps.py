"""What each block does (spike/question-blocks), on made-up rows in memory; reads only.

`entries` stands for entries/search.py: find_entries with an EntryQuery, its periods read
by ask/plain_periods.py; `only` with a name is its name_contains; `group` and `total` are
sum_per_category and entries/totals.py: period_totals; `holdings` is ask/holdings.py:
holdings_for_model's lines. New here: average, a day's or weekday's group in Ask, and
repeats. Amounts stay apart by currency, as everywhere in Yosan.
"""

from collections import defaultdict
from collections.abc import Callable, Mapping, Sequence
from datetime import date, timedelta

from spike_question_blocks import (
    Amounts,
    Data,
    Groups,
    Ranked,
    RecipeRefused,
    Row,
    Rows,
    StepArguments,
    Value,
    check,
)

from ava.ask.plain_periods import Period, period_of_month, period_of_word
from ava.ask.plain_words import PeriodWord


def run(steps: Sequence[StepArguments], data: Data) -> Value:
    """Checks, then runs the recipe on the made-up rows; reads only."""
    check(steps)
    value: Value | None = None
    for step in steps:
        value = RUNNERS[str(step["block"])](step, value, data)
    if value is None:
        raise RecipeRefused("the recipe gives nothing")
    return value


def period_of(text: str, data: Data) -> Period:
    """ "month:2026-09", "month:3" (the latest March), "word:last_week", "day:2026-12-01",
    "months:3" (this month and the two before) or "all"; ask/plain_periods.py does the words."""
    kind, _, rest = text.partition(":")
    today = data.today
    if kind == "word":
        return period_of_word(_period_word(rest), today)
    if kind == "month":
        year, _, month = rest.rpartition("-")
        found = period_of_month(int(month), int(year) if year else None, today)
        if found is None:
            raise RecipeRefused(f"{text}: that month hasn't begun")
        return found
    if kind == "day":
        day = date.fromisoformat(rest)
        return Period(day, day)
    if kind == "months":
        first = today.replace(day=1)
        for _ in range(int(rest) - 1):
            first = (first - timedelta(days=1)).replace(day=1)
        return Period(first, today)
    if kind == "all":
        return Period(min(row.day for row in data.entries), today)
    raise RecipeRefused(f"no period {text!r}")


PERIOD_WORDS: Mapping[str, PeriodWord] = {
    "today": "today",
    "this_week": "this_week",
    "last_week": "last_week",
    "this_month": "this_month",
    "last_month": "last_month",
}


def _period_word(word: str) -> PeriodWord:
    if word not in PERIOD_WORDS:
        raise RecipeRefused(f"no period word {word!r}")
    return PERIOD_WORDS[word]


def _rows(value: Value | None) -> Rows:
    if not isinstance(value, Rows):
        raise RecipeRefused("this step needs rows")
    return value


def _entries(step: StepArguments, _value: Value | None, data: Data) -> Rows:
    period = period_of(str(step["period"]), data)
    side, scope = str(step.get("side", "spending")), str(step.get("scope", "personal"))
    picked = tuple(
        row
        for row in data.entries
        if period.first <= row.day <= period.last
        and row.scope == scope
        and (side == "both" or row.side == side)
    )
    return Rows(picked, period)


def _holdings(step: StepArguments, _value: Value | None, data: Data) -> Rows:
    lines = data.holdings[str(step.get("day", "today"))]
    scope = str(step.get("scope", "personal"))
    return Rows(tuple(line for line in lines if line.scope == scope), None)


def _only(step: StepArguments, value: Value | None, _data: Data) -> Rows:
    """A name is matched as find_entries' name_contains is: any of the words, any case."""
    rows, field = _rows(value), str(step["field"])
    wanted = [str(each).casefold() for each in _listed(step["values"])]

    def keeps(row: Row) -> bool:
        seen = str(getattr(row, field)).casefold()
        if field == "name":
            return any(word in seen for word in wanted)
        return seen in wanted

    return Rows(tuple(row for row in rows.rows if keeps(row)), rows.period)


def _listed(values: object) -> list[object]:
    if not isinstance(values, list):
        raise RecipeRefused("values must be a list")
    return [*values]  # pyright: ignore[reportUnknownVariableType] -- JSON gives a list of unknown items; each is read as str


def _group(step: StepArguments, value: Value | None, _data: Data) -> Groups:
    by, groups = str(step["by"]), defaultdict[str, list[Row]](list)
    for row in _rows(value).rows:
        groups[_group_key(row, by)].append(row)
    return Groups({key: tuple(rows) for key, rows in groups.items()})


def _group_key(row: Row, by: str) -> str:
    if by == "day":
        return row.day.isoformat()
    if by == "weekday":
        return row.day.strftime("%A")
    if by == "month":
        return row.day.strftime("%Y-%m")
    return str(getattr(row, by))


def _sums(rows: Sequence[Row]) -> dict[str, int]:
    sums = defaultdict[str, int](int)
    for row in rows:
        sums[row.currency] += row.amount
    return dict(sums)


def _total(_step: StepArguments, value: Value | None, _data: Data) -> Amounts | Ranked:
    if isinstance(value, Groups):
        return _ranked({key: _sums(rows) for key, rows in value.groups.items()})
    rows = _rows(value).rows
    return Amounts(_sums(rows), len(rows))


def _ranked(totals: Mapping[str, Mapping[str, int]]) -> Ranked:
    by_currency = defaultdict[str, list[tuple[int, str]]](list)
    for key, sums in totals.items():
        for currency, amount in sums.items():
            by_currency[currency].append((amount, key))
    return Ranked(
        {
            currency: [key for _, key in sorted(pairs, reverse=True)]
            for currency, pairs in by_currency.items()
        }
    )


def _average(step: StepArguments, value: Value | None, _data: Data) -> Amounts:
    """Per entry: each currency's total over its own entries. Per day: over every day of the
    period, days with no entry included."""
    rows = _rows(value)
    sums = _sums(rows.rows)
    if step["per"] == "day" and rows.period is not None:
        days = (rows.period.last - rows.period.first).days + 1
        return Amounts({cur: round(total / days) for cur, total in sums.items()}, len(rows.rows))
    counts = defaultdict[str, int](int)
    for row in rows.rows:
        counts[row.currency] += 1
    return Amounts({cur: round(total / counts[cur]) for cur, total in sums.items()}, len(rows.rows))


def _top(step: StepArguments, value: Value | None, _data: Data) -> Rows | Ranked:
    """Biggest first within each currency, as find_entries ranks; newest first across them."""
    count = int(str(step.get("n", 1)))
    if isinstance(value, Ranked):
        return Ranked({cur: keys[:count] for cur, keys in value.by_currency.items()})
    rows = _rows(value)
    if step.get("order") == "newest":
        newest = sorted(rows.rows, key=lambda row: row.day, reverse=True)
        return Rows(tuple(newest[:count]), rows.period)
    picked: list[Row] = []
    for currency in sorted({row.currency for row in rows.rows}):
        same = [row for row in rows.rows if row.currency == currency]
        picked += sorted(same, key=lambda row: row.amount, reverse=True)[:count]
    return Rows(tuple(picked), rows.period)


def _net(step: StepArguments, value: Value | None, _data: Data) -> Amounts:
    """One side's total less the other's: what is left (entries/left_over.py) or net worth."""
    rows = _rows(value).rows
    plus = _sums([row for row in rows if row.side == step["plus"]])
    minus = _sums([row for row in rows if row.side == step["minus"]])
    currencies = plus.keys() | minus.keys()
    return Amounts({cur: plus.get(cur, 0) - minus.get(cur, 0) for cur in currencies}, len(rows))


def _repeats(step: StepArguments, value: Value | None, _data: Data) -> Rows:
    """Names paid in more than one month (with the same amount each time, if asked); the
    latest row of each. New: nothing in Yosan finds what repeats yet."""
    rows = _rows(value)
    by_name = defaultdict[str, list[Row]](list)
    for row in rows.rows:
        by_name[row.name].append(row)
    kept: list[Row] = []
    for same in by_name.values():
        months = {row.day.strftime("%Y-%m") for row in same}
        amounts = {row.amount for row in same}
        if len(months) > 1 and (step.get("same_amount") != "yes" or len(amounts) == 1):
            kept.append(max(same, key=lambda row: row.day))
    return Rows(tuple(sorted(kept, key=lambda row: row.name)), rows.period)


RUNNERS: Mapping[str, Callable[[StepArguments, Value | None, Data], Value]] = {
    "entries": _entries,
    "holdings": _holdings,
    "only": _only,
    "group": _group,
    "total": _total,
    "average": _average,
    "top": _top,
    "net": _net,
    "repeats": _repeats,
}
