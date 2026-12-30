"""Which numbers in a message could be the money, and which only label or count something.

amount.py finds every number that reads as an amount; message.py judges what is left
after this module sets aside the ones a careful reader wouldn't take as money: "tgl 25",
"5 kg", the 2 in "beli 2 kopi 50rb", the 2 in "dune part 2 86400". Anything still in
doubt stays, so the person is asked rather than given a guess (P3).
"""

import re
import string
from typing import Final

from ava.parsing.amount import AmbiguityReason, FoundAmount, find_amounts
from ava.parsing.keywords import (
    COUNTING_VERBS,
    HOW_OFTEN_WORDS,
    MEASURE_WORDS,
    NUMBER_LABEL_WORDS,
    SERIES_PLACE_PATTERN,
    STAGE_LABEL_PHRASES,
    STAGE_LABEL_WORDS,
    STAGE_MEASURE_WORDS,
)
from ava.parsing.spelled import SPELLED_WORDS

# A times sign beside a number, as keywords.PER_ITEM_PATTERN writes it: "2x", "x 2".
TIMES: Final = re.compile(r"[0-9]+ ?[x\u00d7]|[x\u00d7] ?[0-9]+")
# The years a car, a phone or a house is from, beside its price (bug 231). A round hundred
# ("parkir 2000 bensin 20rb") is a price as often as a year, so it stays in doubt.
FIRST_YEAR: Final = 1980
LAST_YEAR: Final = 2035
ROUND_HUNDRED: Final = 100
SERIES_PLACE: Final = re.compile(SERIES_PLACE_PATTERN)


def word_next_to(amount: FoundAmount, cleaned: str) -> tuple[str, str]:
    """The tokens either side of an amount, without punctuation; empty at the text's edge."""
    words_before = cleaned[: amount.start].split()
    words_after = cleaned[amount.end :].split()
    word_before = words_before[-1].strip(string.punctuation) if words_before else ""
    word_after = words_after[0].strip(string.punctuation) if words_after else ""
    return word_before, word_after


def _is_clear_amount(amount: FoundAmount) -> bool:
    return not amount.is_bare or isinstance(amount.value, int)


def _is_item_count(amount: FoundAmount, cleaned: str) -> bool:
    """True for the 2 in "beli 2 kopi 50rb": small, leading, and followed by the item."""
    if isinstance(amount.value, int):
        return False
    is_small_number = amount.value.reason is AmbiguityReason.BELOW_MIN_UNITLESS
    word_before, word_after = word_next_to(amount, cleaned)
    is_leading = not word_before or word_before in COUNTING_VERBS
    is_before_item = word_after.isalpha() and word_after not in SPELLED_WORDS
    return is_small_number and is_leading and is_before_item


def _is_labelled_number(amount: FoundAmount, cleaned: str) -> bool:
    """True for numbers that say what they count: "tgl 25", "5 kg"."""
    word_before, word_after = word_next_to(amount, cleaned)
    return word_before in NUMBER_LABEL_WORDS or word_after in MEASURE_WORDS


def _is_stage_number(amount: FoundAmount, cleaned: str) -> bool:
    """True for a small number beside an age, stage or span word: "umurku 47", "anak ke 3"
    (bug 230), "ke 3 dari 12" (bug 247). A big one stays: "bayar semester 5000000" is the fee."""
    if isinstance(amount.value, int):
        return False
    word_before, word_after = word_next_to(amount, cleaned)
    two_words_before = " ".join(cleaned[: amount.start].split()[-2:])
    is_in_a_series = any(
        place.start() <= amount.start and amount.end <= place.end()
        for place in SERIES_PLACE.finditer(cleaned)
    )
    return (
        word_before in STAGE_LABEL_WORDS
        or two_words_before in STAGE_LABEL_PHRASES
        or word_after in STAGE_MEASURE_WORDS
        or is_in_a_series
    )


def _is_year(amount: FoundAmount, cleaned: str) -> bool:
    """A bare 1980-2035 that is no round hundred: "xenia 2018"."""
    digits = cleaned[amount.start : amount.end]
    if not (amount.is_bare and digits.isdigit()):
        return False
    return FIRST_YEAR <= int(digits) <= LAST_YEAR and int(digits) % ROUND_HUNDRED != 0


def _without_a_year(money: list[FoundAmount], cleaned: str) -> list[FoundAmount]:
    """A year beside the one amount with a unit is the thing's year, not money: "xenia 2018
    taksiran 120jt" is 120jt (bug 231). With any other number left, or the year right before
    the amount, the person is asked."""
    if len(money) != 2:
        return money
    years = [amount for amount in money if _is_year(amount, cleaned)]
    priced = [amount for amount in money if not amount.is_bare]
    if len(years) != 1 or len(priced) != 1:
        return money
    # Right before shorthand it may be part of it, as with "iphone 15 10jt": "servis motor
    # 2024 300rb" still asks.
    year, price = years[0], priced[0]
    is_right_before = year.end <= price.start and not cleaned[year.end : price.start].strip()
    return money if is_right_before else priced


def _is_written_in_full(amount: FoundAmount) -> bool:
    """True for 86400, 86.400 or Rp86.400: sure, and in no shorthand such as 86rb."""
    return isinstance(amount.value, int) and not amount.is_currency_implied


def _is_title_number(amount: FoundAmount, last_amount: FoundAmount, cleaned: str) -> bool:
    """True for the 2 in "nonton dune part 2 86400": a small number right before the last
    amount, which is written in full. Someone who writes 86400 out would have written
    2000, not 2, so the 2 belongs to the name. Next to shorthand ("iphone 15 10jt") the
    15 might be shorthand too, so that still asks."""
    if isinstance(amount.value, int) or amount is last_amount:
        return False
    is_small_number = amount.value.reason is AmbiguityReason.BELOW_MIN_UNITLESS
    is_right_before = not cleaned[amount.end : last_amount.start].strip()
    return is_small_number and is_right_before and _is_written_in_full(last_amount)


def amounts_that_could_be_money(cleaned: str) -> list[FoundAmount]:
    """The amounts in a cleaned message that a reader could take as its money."""
    found = find_amounts(cleaned)
    if not found:
        return []
    has_clear_amount = any(_is_clear_amount(amount) for amount in found)
    money: list[FoundAmount] = []
    for amount in found:
        is_not_money = amount.is_bare and (
            _is_labelled_number(amount, cleaned)
            or _is_stage_number(amount, cleaned)
            or _is_title_number(amount, found[-1], cleaned)
            or (has_clear_amount and _is_item_count(amount, cleaned))
        )
        if not is_not_money:
            money.append(amount)
    return _without_a_year(money, cleaned)


def has_per_item_price(cleaned: str, per_item: re.Pattern[str]) -> bool:
    """Whether the message prices one item ("@25rb", "25rb per porsi", "2 x kopi 25rb"). A
    times sign right before a word for how often ("2x seminggu") says how often instead:
    "les renang jam 3 2x seminggu 400rb" is 400rb (bug 227)."""
    for found in per_item.finditer(cleaned):
        words_after = cleaned[found.end() :].split()
        is_how_often = (
            bool(words_after) and words_after[0].strip(string.punctuation) in HOW_OFTEN_WORDS
        )
        if not (TIMES.fullmatch(found.group(0).strip()) and is_how_often):
            return True
    return False
