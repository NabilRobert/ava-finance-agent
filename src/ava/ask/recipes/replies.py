"""Writes a recipe's answer from what its search found (D155): pure, no model.

The period first, then the figure or the entries, then the line on how it was counted
(counted.py), then, for a period no one named, the offer of every date. Each currency keeps
its own amount (plain_replies.amounts_text); listed entries are the entries table's marker,
filled in with real citations by the caller (answer_tables.fill_table). Nothing found is
said in words, with how many entries came earlier and when the last one was.
"""

from dataclasses import dataclass
from datetime import date

from ava.ask.answer_tables import TABLE_MARKER
from ava.ask.how_many import ENTRY_FORMS, TIME_FORMS, how_many
from ava.ask.plain_lines import LINES as PLAIN_LINES
from ava.ask.plain_periods import Period
from ava.ask.plain_replies import amounts_text, period_text
from ava.ask.recipes.compared import write_comparison
from ava.ask.recipes.counted import counted_line
from ava.ask.recipes.lines import LINES, RecipeLines
from ava.ask.recipes.ratios import write_average, write_share
from ava.ask.recipes.reading import Reading
from ava.ask.recipes.run import Counted
from ava.entries.search import EntrySearch
from ava.metadata.vocabulary import EntryDirection


@dataclass(frozen=True)
class Chosen:
    """The reading answered, what its recipe found, and, when that was nothing, the newest
    entry over every date (None: nothing earlier was looked for). For a comparison or a
    share, also what the second total found: the other period, or the whole (None for any
    other reading)."""

    reading: Reading
    counted: Counted
    earlier: EntrySearch | None = None
    second: Counted | None = None


def _when(reading: Reading, lines: RecipeLines, language: str) -> str:
    if reading.period is None:
        return lines.every_date
    dates = period_text(reading.period, language)
    return lines.this_month.format(dates=dates) if reading.is_period_assumed else dates


def _subject(reading: Reading, lines: RecipeLines) -> str:
    """ "pengeluaran untuk "grab" atau "gojek"": the side, then the names or category."""
    words = [lines.income if reading.side == EntryDirection.INCOME else lines.spending]
    if reading.names:
        quoted = lines.names_joined.join(f'"{name}"' for name in reading.names)
        words.append(lines.on_names.format(names=quoted))
    if reading.category is not None:
        words.append(lines.in_category.format(category=reading.category))
    return " ".join(words)


def _figures(chosen: Chosen, language: str, when: str, subject: str) -> str:
    """The total or the count, then its biggest entries; a heading over the entries asked."""
    lines, found, reading = LINES[language], chosen.counted.found, chosen.reading
    amounts = amounts_text(found.totals.get(reading.side, {}), PLAIN_LINES[language])
    count = found.entry_count
    shown = {
        "when": when,
        "subject": subject,
        "amounts": amounts,
        "entries": how_many(count, ENTRY_FORMS[language]),
        "times": how_many(count, TIME_FORMS[language]),
    }
    match reading.asking:
        case "total" | "count":
            line = lines.total if reading.asking == "total" else lines.count
            text = line.format(**shown)
            return f"{text}\n\n{lines.examples}\n{TABLE_MARKER}" if found.rows else text
        case "biggest":
            line = lines.biggest_each if len(found.currencies) > 1 else lines.biggest
            return f"{line.format(**shown)}\n{TABLE_MARKER}"
        case "last":
            return f"{lines.last.format(**shown)}\n{TABLE_MARKER}"
        case "list":
            return f"{lines.listed.format(**shown)}\n{TABLE_MARKER}"
        case "compare" | "share" | "average":
            return _divided(chosen, language, when, subject)


def _divided(chosen: Chosen, language: str, when: str, subject: str) -> str:
    """A comparison, a share or an average: a figure code works out from what it found."""
    found, reading, heading = chosen.counted.found, chosen.reading, f"{when}, {subject}"
    if reading.asking == "average":
        return write_average(reading, found, heading, language)
    assert chosen.second is not None  # answer.py runs the second total's recipe too
    if reading.asking == "share":
        return write_share(reading, found, chosen.second.found, heading, language)
    return write_comparison(reading, found, chosen.second.found, subject, language)


def _nothing(chosen: Chosen, language: str, when: str, subject: str) -> str:
    lines = LINES[language]
    text = lines.nothing.format(when=when, subject=subject)
    earlier = chosen.earlier
    day = earlier.rows[0]["occurred_on"] if earlier is not None and earlier.rows else None
    if earlier is None or not isinstance(day, date):
        return text
    shown = period_text(Period(day, day), language)
    entries = how_many(earlier.entry_count, ENTRY_FORMS[language])
    return f"{text} {lines.earlier.format(entries=entries, day=shown)}"


def write_recipe_answer(chosen: Chosen, language: str) -> str:
    """The answer, in Indonesian or English; the entries table's marker where rows go."""
    lines, reading = LINES[language], chosen.reading
    when, subject = _when(reading, lines, language), _subject(reading, lines)
    is_nothing = chosen.counted.found.entry_count == 0 and chosen.reading.asking != "compare"
    if is_nothing:
        body = _nothing(chosen, language, when, subject)
    else:
        body = _figures(chosen, language, when, subject)
    paragraphs = [body[:1].upper() + body[1:], counted_line(chosen.counted, language)]
    if chosen.second is not None and chosen.reading.asking == "compare":
        paragraphs.append(counted_line(chosen.second, language))
    if reading.is_period_assumed:
        paragraphs.append(lines.offer)
    return "\n\n".join(paragraphs)
