"""The sentences of a recipe's answer (D155), in Indonesian and English.

Every answer starts with the period it used: the dates named, "Bulan ini (…)" when none was
named, or "Selama ini" for every date. Nothing found is said in words, with what came
earlier; an assumed period ends with the offer of every date ("Kirim "semua" …"), which
is a follow-up that changes only the period (answer.py).
"""

from dataclasses import dataclass
from typing import Final


@dataclass(frozen=True)
class RecipeLines:
    this_month: str  # {dates}: no period named
    every_date: str
    spending: str
    income: str
    on_names: str  # {names}
    in_category: str  # {category}
    names_joined: str
    total: str  # {when}, {subject}, {amounts}, {count}
    count: str  # {when}, {subject}, {count}, {amounts}
    biggest: str  # {when}, {subject}
    last: str  # {when}, {subject}
    listed: str  # {when}, {subject}
    nothing: str  # {when}, {subject}
    earlier: str  # {count}, {day}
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
        total="{when}, {subject}: {amounts}, dari {count} catatan.",
        count="{when}, {subject}: {count} kali, totalnya {amounts}.",
        biggest="{when}, {subject} yang terbesar:",
        last="{when}, {subject} yang terakhir dicatat:",
        listed="{when}, {subject} yang terbaru:",
        nothing="{when}, {subject}: belum ada yang dicatat.",
        earlier="Sebelumnya ada {count} catatan, yang terakhir {day}.",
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
        total="{when}, {subject}: {amounts}, from {count} entries.",
        count="{when}, {subject}: {count} times, {amounts} in all.",
        biggest="{when}, the biggest {subject}:",
        last="{when}, the last {subject} noted:",
        listed="{when}, the newest {subject}:",
        nothing="{when}, {subject}: nothing noted yet.",
        earlier="Earlier there are {count} entries, the last on {day}.",
        offer='Send "all" for every date.',
        examples="The biggest:",
    ),
}
