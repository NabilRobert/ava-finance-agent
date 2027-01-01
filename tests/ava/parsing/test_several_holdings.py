"""A holding, and other holdings or entries in the same message, are told apart
(parsing/several_holdings.py). Every message is made up."""

import pytest

from ava.metadata.vocabulary import HoldingSide
from ava.parsing.holdings import read_holding
from ava.parsing.several_holdings import separate_holdings


@pytest.mark.parametrize(
    ("message", "parts"),
    [
        ("tabungan bca 5jt, dana darurat 10jt", ["tabungan bca 5jt", "dana darurat 10jt"]),
        ("tabungan bca 5jt dan emas 10 gram", ["tabungan bca 5jt", "emas 10 gram"]),
        ("tabungan bca 5jt\ndeposito 1,5jt", ["tabungan bca 5jt", "deposito 1,5jt"]),
        (
            "tabungan bca 5jt, emas 10 gram, hutang budi 1jt",
            ["tabungan bca 5jt", "emas 10 gram", "hutang budi 1jt"],
        ),
        # "aset" is said of each, so each can be sent on its own.
        ("aset BBCA 30jt, ANTM 5jt", ["aset BBCA 30jt", "aset ANTM 5jt"]),
        ("aset: mobil 90jt, motor 15jt", ["aset: mobil 90jt", "aset motor 15jt"]),
        # So is "tabungan", for another bank.
        ("tabungan bca 5jt, mandiri 3jt", ["tabungan bca 5jt", "tabungan mandiri 3jt"]),
    ],
)
def test_each_holding_with_its_amount_is_a_message_of_its_own(
    message: str, parts: list[str]
) -> None:
    assert separate_holdings(message, "IDR", ()) == parts


@pytest.mark.parametrize(
    ("message", "parts"),
    [
        ("tabungan bca 5jt, kopi 25rb", ["tabungan bca 5jt", "kopi 25rb"]),
        ("tabungan bca 5jt dan gaji 10jt", ["tabungan bca 5jt", "gaji 10jt"]),
        ("tabungan bca 5jt, kopi 2 25rb", ["tabungan bca 5jt", "kopi 2 25rb"]),
        ("savings 5jt and lunch 50k", ["savings 5jt", "lunch 50k"]),
        (
            "tabungan bca 5jt, mandiri 3jt, makan 25rb",
            ["tabungan bca 5jt", "tabungan mandiri 3jt", "makan 25rb"],
        ),
    ],
)
def test_an_entry_after_a_holding_is_a_message_of_its_own(message: str, parts: list[str]) -> None:
    assert separate_holdings(message, "IDR", ()) == parts


@pytest.mark.parametrize(
    ("message", "parts"),
    [
        ("cicilan motor 1,2jt, tabungan 5jt", ["tabungan 5jt", "cicilan motor 1,2jt"]),
        ("cicilan motor 1,2jt dan emas 10 gram", ["emas 10 gram", "cicilan motor 1,2jt"]),
        ("emas 10 gram, nyicil laptop 500rb", ["emas 10 gram", "nyicil laptop 500rb"]),
    ],
)
def test_a_payment_beside_a_holding_is_a_message_of_its_own(message: str, parts: list[str]) -> None:
    """The holding is drafted, so it comes first; the chats say to send the payment alone."""
    assert read_holding(message) is not None  # or the chats would take it all as one entry
    assert separate_holdings(message, "IDR", ()) == parts


@pytest.mark.parametrize(
    "message",
    [
        "cicilan motor 500rb, mobil 1jt",  # two payments, no car owned
        "cicilan motor 500rb dan laptop 300rb",
        "cicilan motor, 1,2jt",
    ],
)
def test_payments_side_by_side_are_no_holding(message: str) -> None:
    assert read_holding(message) is None


@pytest.mark.parametrize(
    "message",
    [
        "emas 10 gram, beli 14jt",
        "emas 10 gram, dari gaji 5jt",
        "tabungan bca 5jt, bunga 50rb",
        "tabungan bca 5jt, target 10jt",
        "tabungan bca 5jt, buat makan 3jt",
        "tabungan bca 5jt, dikasih ibu 300rb",
    ],
)
def test_an_amount_that_tells_of_the_holding_is_no_entry(message: str) -> None:
    assert separate_holdings(message, "IDR", ()) == [message]


@pytest.mark.parametrize(
    "message",
    [
        "tabungan bca 5jt",
        "tabungan budi dan ani 5jt",
        "tabungan bca 5jt, buat nikah",
        "tabungan bca 1.500.000,50",
        "kopi 25rb, tabungan bca 5jt",
        "emas 10 gram, 15jt",
        "hutang budi 1jt, mandiri 3jt",
    ],
)
def test_one_holding_is_never_cut_up(message: str) -> None:
    assert separate_holdings(message, "IDR", ()) == [message]


def test_a_kind_of_ones_own_counts_as_a_holding() -> None:
    own_kinds = (("Saham", HoldingSide.OWNED),)
    message = "tabungan bca 5jt, saham bbca 10jt"
    assert separate_holdings(message, "IDR", own_kinds) == ["tabungan bca 5jt", "saham bbca 10jt"]
    assert separate_holdings(message, "IDR", ()) == [message]
