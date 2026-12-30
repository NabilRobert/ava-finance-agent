"""Several holdings in one message are told apart (parsing/several_holdings.py). Every
message is made up."""

import pytest

from ava.metadata.vocabulary import HoldingSide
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
    "message",
    [
        "tabungan bca 5jt",
        "tabungan budi dan ani 5jt",
        "tabungan bca 5jt, buat nikah",
        "tabungan bca 1.500.000,50",
        "tabungan bca 5jt, makan 25rb",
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
