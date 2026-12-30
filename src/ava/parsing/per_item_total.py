"""The total beside a price each (bug 238): "risol 4 biji @3rb total 12rb" is 12rb, because
4 times 3rb makes it. When no count times a price each makes the total, the person is asked,
as before (P3): "kopi 2 @25rb total 60rb" may hold a mistake.
"""

import re
from itertools import product
from typing import Final

from ava.parsing.amount import FoundAmount
from ava.parsing.keywords import PER_ITEM_PATTERN, TOTAL_WORDS
from ava.parsing.money_numbers import has_per_item_price, word_next_to

WHOLE_NUMBER: Final = re.compile(r"(?<![0-9.,])[0-9]+(?![0-9.,])")
PER_ITEM: Final = re.compile(PER_ITEM_PATTERN)


def total_that_fits(cleaned: str, money: list[FoundAmount]) -> FoundAmount | None:
    """The last amount, when a price each stands beside it, "total" or "jadi" before it, and
    a count times a price each makes it; None otherwise."""
    if not money:
        return None  # foreign digits alone: "097r²b"
    total = money[-1]
    word_before, _ = word_next_to(total, cleaned)
    if word_before not in TOTAL_WORDS or not has_per_item_price(cleaned, PER_ITEM):
        return None
    prices_each = [amount.value for amount in money[:-1] if _is_priced(amount)]
    for count, each in product(_counts_before(cleaned, money, total.start), prices_each):
        if isinstance(each, int) and count * each == total.value:
            return total
    return None


def money_named(cleaned: str, money: list[FoundAmount]) -> list[FoundAmount]:
    """The total alone when it fits; else every amount."""
    total = total_that_fits(cleaned, money)
    return money if total is None else [total]


def _is_priced(amount: FoundAmount) -> bool:
    return not amount.is_bare and isinstance(amount.value, int)


def _counts_before(cleaned: str, money: list[FoundAmount], end: int) -> list[int]:
    """Whole numbers before `end` that aren't part of a priced amount ("3" in "@3rb")."""
    masked = cleaned[:end]
    for amount in money:
        if _is_priced(amount) and amount.end <= end:
            masked = (
                masked[: amount.start] + " " * (amount.end - amount.start) + masked[amount.end :]
            )
    return [int(found.group()) for found in WHOLE_NUMBER.finditer(masked)]
