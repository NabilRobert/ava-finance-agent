"""Money someone gave the person is money in, also when it is meant for something
(parsing/given_money.py). Every message is made up."""

import pytest

from ava.parsing.message import Direction, ParsedEntry, read_message, read_name


def _side_of(message: str) -> Direction:
    entry = read_message(message)
    assert isinstance(entry, ParsedEntry)
    return entry.direction


@pytest.mark.parametrize(
    "message",
    [
        "dikasih tante 400rb",
        "dikasih uang 200rb sama om",
        "dikasih om budi duit 200rb",
        "dikasih ibu 300rb",
        "aku dikasih 300rb",
        "aku dikasih adik 50rb",
        "ditransfer papa 2jt",
        "aunt gave me 400k",
    ],
)
def test_money_given_by_someone_is_income(message: str) -> None:
    assert _side_of(message) is Direction.INCOME


@pytest.mark.parametrize(
    "message",
    [
        "dikasih tante, buat beli sepatu 400rb",
        "dikasih tante 400rb buat beli sepatu",
        "dikasih ortu 1jt buat bayar kos",
        "dikasih mama 500rb, buat beli sepatu sama bayar kos",
        "dikasih mama uang jajan 50rb",
        "dapat uang dari mama buat bayar kos 1jt",
        "got 400k from aunt to buy shoes",
    ],
)
def test_what_the_given_money_is_for_does_not_make_it_spending(message: str) -> None:
    assert _side_of(message) is Direction.INCOME


@pytest.mark.parametrize(
    "message",
    [
        "dikasih ke adik 50rb",
        "adik dikasih mama 50rb",
        "tukang parkir dikasih 5rb",
        # "ke" is often left out with these: more likely given away than received.
        "dikasih adik 50rb",
        "dikasih ibu pengemis 5rb",
        "dikasih anak yatim 100rb",
    ],
)
def test_money_given_to_someone_else_is_not_income(message: str) -> None:
    assert _side_of(message) is Direction.SPENDING


@pytest.mark.parametrize(
    "message",
    [
        "beli sepatu 400rb, dikasih tante uangnya",
        "dikasih mama 500rb, beli sepatu",
        "dapat uang dari mama, beli sepatu 400rb",
        "abis dikasih mama, makan bakso 25rb",
        "uang kos ditransfer papa 1jt",
    ],
)
def test_a_purchase_beside_the_given_money_stays_spending(message: str) -> None:
    assert _side_of(message) is Direction.SPENDING


@pytest.mark.parametrize(
    "message", ["dikasih tante sepatu 400rb", "dikasih temen bon 45rb", "dikasih om pinjaman 1jt"]
)
def test_a_thing_a_bill_or_a_loan_given_is_no_money_in(message: str) -> None:
    assert _side_of(message) is Direction.SPENDING


def test_a_bare_amounts_name_says_who_gave_it() -> None:
    named = read_name("dikasih tante buat beli sepatu")
    assert named is not None and named.direction is Direction.INCOME
