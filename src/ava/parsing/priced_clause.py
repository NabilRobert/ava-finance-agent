"""The clause that holds the amount decides its side once the income is over or in the
background (bug 234): "abis lembur, grabfood 40rb" is food bought after overtime, never 40rb of
salary.

Otherwise the income word wins, as before: money received is often named by what it is for
("dapet kiriman ibu, uang makan 500rb", "gaji bulan ini, tunjangan transport 500rb"), and a
priced clause that starts with such a word ("uang", "buat") is the money received.
"""

import re
from typing import Final

from ava.parsing.amount import FoundAmount
from ava.parsing.holding_place import CLAUSE_MARK
from ava.parsing.keywords import (
    DEFAULT_SPENDING_CATEGORY,
    MEASURE_WORDS,
    MONEY_IN_PATTERN,
    OTHER_INCOME_WORDS,
    SALARY_WORDS,
)
from ava.parsing.starter_words import starter_category

WORD: Final = re.compile("[a-z]+")
MONEY_IN: Final = re.compile(MONEY_IN_PATTERN)
INCOME_WORDS: Final = SALARY_WORDS | OTHER_INCOME_WORDS
# Words saying the income before is over or only the background: "abis lembur", "sambil gajian".
OVER_WORDS: Final = frozenset("abis habis selesai kelar pulang sambil lagi after while".split())
# What money received is named by: "uang makan", "buat jajan", "tunjangan", "voucher".
FOR_WORDS: Final = frozenset("uang buat tunjangan voucher".split())
# "dapet" before a count is what came with the purchase, no money in: "pulsa 50rb dapet 10 gb"
# (bug 243).
GOT_WORDS: Final = frozenset("dapat dapet".split())
GOT_WORD: Final = re.compile(rf"\b(?:{'|'.join(GOT_WORDS)})\b")
GOT_A_COUNT: Final = re.compile(
    rf"\b(?:{'|'.join(GOT_WORDS)}) [0-9]+(?:[.,][0-9]+)? ?(?:{'|'.join(MEASURE_WORDS)})\b"
)


def without_got_counts(words: list[str], cleaned: str) -> list[str]:
    """`words` less "dapet" when every "dapet" names a count that came with it."""
    got = GOT_WORD.findall(cleaned)
    if not got or len(got) != len(GOT_A_COUNT.findall(cleaned)):
        return words
    return [word for word in words if word not in GOT_WORDS]


def spends_in_the_priced_clause(cleaned: str, amount: FoundAmount) -> bool:
    """Whether the amount's clause names something bought and no money coming in."""
    start = 0
    for mark in CLAUSE_MARK.finditer(cleaned):
        if mark.start() >= amount.end:
            break
        start = mark.end()
    if start == 0 or OVER_WORDS.isdisjoint(WORD.findall(cleaned[:start])):
        return False  # the income word sits beside the amount, or is still the news
    ends = [mark.start() for mark in CLAUSE_MARK.finditer(cleaned, amount.end)]
    clause = cleaned[start : ends[0] if ends else len(cleaned)]
    name = clause.replace(cleaned[amount.start : amount.end], " ")
    if name.split()[:1] and name.split()[0] in FOR_WORDS:
        return False
    if not INCOME_WORDS.isdisjoint(WORD.findall(name)) or MONEY_IN.search(name):
        return False
    # Lainnya's listed words ("transfer") go either way, so they name nothing bought here.
    return starter_category(name) not in {None, DEFAULT_SPENDING_CATEGORY}
