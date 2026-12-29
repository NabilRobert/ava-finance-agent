"""The words of where_went.py's answer (D155), Indonesian and English: figures only, never
why and never a judgement ("boros" is never said)."""

from dataclasses import dataclass
from typing import Final


@dataclass(frozen=True)
class WhereLines:
    spending: str  # the subject of the comparison's first line
    no_earlier: str  # {first}, {amounts}, {second}
    rose_most: str
    biggest: str
    category: str  # {category}, {now}
    category_new: str  # {category}, {now}: nothing in it on the same days before
    category_rose: str  # {category}, {now}, {rise}, {before}
    category_fell: str  # {category}, {now}, {rise}, {before}
    not_why: str


LINES: Final[dict[str, WhereLines]] = {
    "id": WhereLines(
        spending="pengeluaran",
        no_earlier=(
            "{first}, pengeluaran: {amounts}. Pada {second} belum ada pengeluaran yang dicatat, "
            "jadi belum ada pembanding; ini ke mana saja uangnya."
        ),
        rose_most="Kategori yang paling naik:",
        biggest="Kategori terbesar:",
        category="{category}: {now}.",
        category_new="{category}: {now}, sebelumnya belum ada.",
        category_rose="{category}: {now}, naik {rise} dari {before}.",
        category_fell="{category}: {now}, turun {rise} dari {before}.",
        not_why="Ini menunjukkan ke mana uangnya, bukan kenapa.",
    ),
    "en": WhereLines(
        spending="spending",
        no_earlier=(
            "{first}, spending: {amounts}. Nothing was noted on {second}, so there is nothing "
            "to compare with; this is where the money went."
        ),
        rose_most="The categories that rose most:",
        biggest="The biggest categories:",
        category="{category}: {now}.",
        category_new="{category}: {now}, nothing before.",
        category_rose="{category}: {now}, up {rise} from {before}.",
        category_fell="{category}: {now}, down {rise} from {before}.",
        not_why="This shows where the money went, not why.",
    ),
}
