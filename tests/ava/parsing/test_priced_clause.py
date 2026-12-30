"""The amount's own clause decides its side (bug 234, parsing/priced_clause.py). Every
message is made up."""

import pytest

from ava.parsing.message import Direction, ParsedEntry, read_message


@pytest.mark.parametrize(
    ("message", "category"),
    [
        ("abis lembur, grabfood 40rb", "Makan"),
        ("pulang lembur, makan sate 50rb", "Makan"),
        ("lagi lembur, bensin 30rb", "Transport"),
    ],
)
def test_something_bought_once_the_income_is_over_is_spending(message: str, category: str) -> None:
    entry = read_message(message)
    assert isinstance(entry, ParsedEntry)
    assert (entry.direction, entry.category) == (Direction.SPENDING, category)


@pytest.mark.parametrize(
    "message",
    [
        "lembur 200rb",
        "abis lembur, transfer 2jt",
        "jual kue, laku 150rb",
        # Money received, named by what it is for: no word says the income is over.
        "dapet kiriman ibu, uang makan 500rb",
        "dapat transferan papa, buat jajan 300rb",
        "gajian nih, uang makan 750rb",
        "gaji bulan ini, tunjangan transport 500rb",
        "lembur, uang makan 50rb",
        "bonus kantor, voucher makan 200rb",
        "refund tokopedia, baju 150rb",
        # Over, but the priced clause names the money received.
        "abis lembur, uang makan 50rb",
    ],
)
def test_an_income_word_wins_unless_the_income_is_over_and_something_is_bought(
    message: str,
) -> None:
    entry = read_message(message)
    assert isinstance(entry, ParsedEntry)
    assert entry.direction == Direction.INCOME
