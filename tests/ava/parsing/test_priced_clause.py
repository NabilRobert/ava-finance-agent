"""The amount's own clause decides its side (bug 234, parsing/priced_clause.py). Every
message is made up."""

import pytest

from ava.parsing.message import Direction, ParsedEntry, read_message


@pytest.mark.parametrize(
    ("message", "category"),
    [("abis lembur, grabfood 40rb", "Makan"), ("dapet bonus, makan bareng 50rb", "Makan")],
)
def test_food_bought_after_an_income_word_is_spending(message: str, category: str) -> None:
    entry = read_message(message)
    assert isinstance(entry, ParsedEntry)
    assert (entry.direction, entry.category) == (Direction.SPENDING, category)


@pytest.mark.parametrize(
    "message", ["lembur 200rb", "abis lembur, transfer 2jt", "jual kue, laku 150rb"]
)
def test_an_income_word_still_says_income_with_nothing_bought_beside_the_amount(
    message: str,
) -> None:
    entry = read_message(message)
    assert isinstance(entry, ParsedEntry)
    assert entry.direction == Direction.INCOME
