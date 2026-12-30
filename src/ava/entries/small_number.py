"""A small bare number in a long message that names nothing bought (bug 230): "aku udah nyoba
berkali kali selama ini tapi tetep gagal 3" is no entry of Rp3 or Rp3.000, so it is asked.

Strict, since an entry lost is the worst mistake: a spending verb, an income word or a word the
starter lists put in a category keeps the message as it is, and so does any number with a unit.
"tadi siang makan padang bareng temen kantor 45" still asks which amount.
"""

import re
from typing import Final

from ava.parsing.amount import clean_text
from ava.parsing.keywords import COUNTING_VERBS, OTHER_INCOME_WORDS, SALARY_WORDS, SPENDING_VERBS
from ava.parsing.money_numbers import amounts_that_could_be_money
from ava.parsing.starter_words import starter_category

# About the shortest a sentence about something else runs; an entry is mostly 2-5 words.
LONG_MESSAGE_WORDS: Final = 8
WORD: Final = re.compile("[a-z]+")
ENTRY_WORDS: Final = SPENDING_VERBS | COUNTING_VERBS | SALARY_WORDS | OTHER_INCOME_WORDS


def is_a_small_number_in_a_long_message(text: str) -> bool:
    """Whether `text` is long, holds only small bare numbers, and names nothing bought."""
    cleaned = clean_text(text)
    if len(cleaned.split()) < LONG_MESSAGE_WORDS:
        return False
    money = amounts_that_could_be_money(cleaned)
    if not money or any(not amount.is_bare or isinstance(amount.value, int) for amount in money):
        return False  # isinstance: a bare number of 1.000 or more is read as rupiah
    if not ENTRY_WORDS.isdisjoint(WORD.findall(cleaned)):
        return False
    return starter_category(cleaned) is None
