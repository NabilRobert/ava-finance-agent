"""Whether a message pays an instalment ("cicilan motor 1,2jt") or says what is still owed
("sisa cicilan motor 13,8jt"), for parsing/holdings.py (D162).

The word decides: cicilan, nyicil or angsuran beside an amount is a payment, so it stays an
entry; utang or pinjaman beside one is a debt. A message that says it is what is left
("sisa", "tinggal") is a debt with either word.
"""

import re
from typing import Final

from ava.parsing.holding_words import INSTALMENT_WORDS, STILL_OWED_WORDS
from ava.parsing.money_numbers import amounts_that_could_be_money


def _any_word_of(words: tuple[str, ...]) -> re.Pattern[str]:
    return re.compile(rf"\b(?:{'|'.join(map(re.escape, words))})\b")


INSTALMENT: Final = _any_word_of(INSTALMENT_WORDS)
STILL_OWED: Final = _any_word_of(STILL_OWED_WORDS)


def pays_an_instalment(cleaned: str) -> bool:
    """Whether `cleaned` (amount.py: clean_text) names an instalment and its amount, and
    doesn't say the amount is what is left."""
    if INSTALMENT.search(cleaned) is None or STILL_OWED.search(cleaned) is not None:
        return False
    return bool(amounts_that_could_be_money(cleaned))
