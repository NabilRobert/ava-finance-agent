"""The clause that holds the amount decides its side (bug 234): "abis lembur, grabfood 40rb"
is food bought after overtime, never 40rb of salary.

An income word elsewhere in the message still says income when the amount's own clause holds
no spending name: "lembur 200rb" and "abis lembur, transfer 2jt" stay money in.
"""

import re
from typing import Final

from ava.parsing.amount import FoundAmount
from ava.parsing.holding_place import CLAUSE_MARK
from ava.parsing.keywords import (
    DEFAULT_SPENDING_CATEGORY,
    MONEY_IN_PATTERN,
    OTHER_INCOME_WORDS,
    SALARY_WORDS,
)
from ava.parsing.starter_words import starter_category

WORD: Final = re.compile("[a-z]+")
MONEY_IN: Final = re.compile(MONEY_IN_PATTERN)
INCOME_WORDS: Final = SALARY_WORDS | OTHER_INCOME_WORDS


def spends_in_the_priced_clause(cleaned: str, amount: FoundAmount) -> bool:
    """Whether the amount's clause names something bought and no money coming in."""
    start = 0
    for mark in CLAUSE_MARK.finditer(cleaned):
        if mark.start() >= amount.end:
            break
        start = mark.end()
    if start == 0:
        return False  # one clause: the income word sits beside the amount
    ends = [mark.start() for mark in CLAUSE_MARK.finditer(cleaned, amount.end)]
    clause = cleaned[start : ends[0] if ends else len(cleaned)]
    name = clause.replace(cleaned[amount.start : amount.end], " ")
    if not INCOME_WORDS.isdisjoint(WORD.findall(name)) or MONEY_IN.search(name):
        return False
    # Lainnya's listed words ("transfer") go either way, so they name nothing bought here.
    return starter_category(name) not in {None, DEFAULT_SPENDING_CATEGORY}
