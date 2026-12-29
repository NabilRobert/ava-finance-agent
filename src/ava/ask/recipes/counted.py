"""The one line under a recipe's answer saying how it was counted (D155), id and en.

"Dihitung dari pengeluaran 1-29 Desember 2026, nama berisi "grab" atau "gojek": 6 catatan."
Every part of the recipe is in it, so a misreading shows: the side, the dates (or every
date), the names and the category kept, and how many entries the figures cover. With no
entry found it says so in words, never a total of Rp0.
"""

from dataclasses import dataclass
from typing import Final

from ava.ask.plain_replies import period_text
from ava.ask.recipes.blocks import Entries, Only, Top
from ava.ask.recipes.run import Counted
from ava.metadata.vocabulary import EntryDirection


@dataclass(frozen=True)
class CountedLines:
    counted: str  # {basis}, then the ending
    nothing: str  # {basis}
    spending: str
    income: str
    both_sides: str
    every_date: str
    names: str  # {names}
    names_joined: str
    category: str  # {category}
    total_ending: str  # {count}
    biggest_ending: str  # {top}, {count}
    newest_ending: str
    biggest_one_ending: str  # {count}
    newest_one_ending: str


LINES: Final[dict[str, CountedLines]] = {
    "id": CountedLines(
        counted="Dihitung dari {basis}",
        nothing="Tidak ada catatan yang cocok: {basis}.",
        spending="pengeluaran",
        income="pemasukan",
        both_sides="pengeluaran dan pemasukan",
        every_date="semua tanggal",
        names="nama berisi {names}",
        names_joined=" atau ",
        category="kategori {category}",
        total_ending=": {count} catatan.",
        biggest_ending=", {top} terbesar dari {count} catatan.",
        newest_ending=", {top} terbaru dari {count} catatan.",
        biggest_one_ending=", yang terbesar dari {count} catatan.",
        newest_one_ending=", yang terbaru dari {count} catatan.",
    ),
    "en": CountedLines(
        counted="Counted from {basis}",
        nothing="No entries match: {basis}.",
        spending="spending",
        income="income",
        both_sides="spending and income",
        every_date="every date",
        names="names with {names}",
        names_joined=" or ",
        category="category {category}",
        total_ending=": {count} entries.",
        biggest_ending=", the {top} biggest of {count} entries.",
        newest_ending=", the {top} newest of {count} entries.",
        biggest_one_ending=", the biggest of {count} entries.",
        newest_one_ending=", the newest of {count} entries.",
    ),
}


def _side(side: EntryDirection | None, lines: CountedLines) -> str:
    if side == EntryDirection.SPENDING:
        return lines.spending
    if side == EntryDirection.INCOME:
        return lines.income
    return lines.both_sides


def _basis(counted: Counted, language: str) -> str:
    """ "pengeluaran 1-29 Desember 2026, nama berisi "kopi"": every part of the recipe."""
    lines = LINES[language]
    entries = counted.recipe[0]
    assert isinstance(entries, Entries)  # blocks.check: a recipe starts with its entries
    when = lines.every_date if entries.period is None else period_text(entries.period, language)
    parts = [f"{_side(entries.side, lines)} {when}"]
    for step in counted.recipe:
        if isinstance(step, Only) and step.field == "name":
            quoted = lines.names_joined.join(f'"{name}"' for name in step.values)
            parts.append(lines.names.format(names=quoted))
        elif isinstance(step, Only):
            parts.append(lines.category.format(category=step.values[0]))
    return ", ".join(parts)


def _ending(counted: Counted, lines: CountedLines) -> str:
    last, count = counted.recipe[-1], counted.found.entry_count
    if not isinstance(last, Top):
        return lines.total_ending.format(count=count)
    if last.count == 1:
        one = lines.newest_one_ending if last.order == "newest" else lines.biggest_one_ending
        return one.format(count=count)
    many = lines.newest_ending if last.order == "newest" else lines.biggest_ending
    return many.format(top=last.count, count=count)


def counted_line(counted: Counted, language: str) -> str:
    """How the recipe counted, in Indonesian or English; "nothing found" said in words."""
    lines = LINES[language]
    basis = _basis(counted, language)
    if counted.found.entry_count == 0:
        return lines.nothing.format(basis=basis)
    return lines.counted.format(basis=basis) + _ending(counted, lines)
