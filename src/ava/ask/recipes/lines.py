"""The sentences of a recipe's answer (D155), in Indonesian and English.

Every answer starts with the period it used: the dates named, "Bulan ini (…)" when none was
named, or "Selama ini" for every date. Nothing found is said in words, with what came
earlier; an assumed period ends with the offer of every date ("Kirim "semua" …"), which
is a follow-up that changes only the period (answer.py).
"""

from dataclasses import dataclass
from typing import Final

# How many, one and many: "1 entry", "2 entries". Indonesian says both alike.
ENTRY_WORDS: Final[dict[str, tuple[str, str]]] = {
    "id": ("catatan", "catatan"),
    "en": ("entry", "entries"),
}
TIME_WORDS: Final[dict[str, tuple[str, str]]] = {"id": ("kali", "kali"), "en": ("time", "times")}


def how_many(count: int, words: tuple[str, str]) -> str:
    """ "1 entry" or "3 entries", from a pair of one and many."""
    one, many = words
    return f"{count} {one if count == 1 else many}"


@dataclass(frozen=True)
class RecipeLines:
    this_month: str  # {dates}: no period named
    every_date: str
    spending: str
    income: str
    on_names: str  # {names}
    in_category: str  # {category}
    names_joined: str
    total: str  # {when}, {subject}, {amounts}, {entries} (how_many)
    count: str  # {when}, {subject}, {times} (how_many), {amounts}
    biggest: str  # {when}, {subject}
    last: str  # {when}, {subject}
    listed: str  # {when}, {subject}
    nothing: str  # {when}, {subject}
    earlier: str  # {entries}, {day}
    offer: str
    examples: str


LINES: Final[dict[str, RecipeLines]] = {
    "id": RecipeLines(
        this_month="Bulan ini ({dates})",
        every_date="Selama ini",
        spending="pengeluaran",
        income="pemasukan",
        on_names="untuk {names}",
        in_category="kategori {category}",
        names_joined=" atau ",
        total="{when}, {subject}: {amounts}, dari {entries}.",
        count="{when}, {subject}: {times}, totalnya {amounts}.",
        biggest="{when}, {subject} yang terbesar:",
        last="{when}, {subject} yang terakhir dicatat:",
        listed="{when}, {subject} yang terbaru:",
        nothing="{when}, {subject}: belum ada yang dicatat.",
        earlier="Sebelumnya ada {entries}, yang terakhir {day}.",
        offer='Kirim "semua" untuk semua tanggal.',
        examples="Yang terbesar:",
    ),
    "en": RecipeLines(
        this_month="This month ({dates})",
        every_date="Over every date",
        spending="spending",
        income="income",
        on_names="on {names}",
        in_category="in {category}",
        names_joined=" or ",
        total="{when}, {subject}: {amounts}, from {entries}.",
        count="{when}, {subject}: {times}, {amounts} in all.",
        biggest="{when}, the biggest {subject}:",
        last="{when}, the last {subject} noted:",
        listed="{when}, the newest {subject}:",
        nothing="{when}, {subject}: nothing noted yet.",
        earlier="Earlier: {entries}, the last on {day}.",
        offer='Send "all" for every date.',
        examples="The biggest:",
    ),
}
