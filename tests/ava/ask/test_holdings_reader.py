"""The holdings reader (D155): every word known gives one shape; anything else, none."""

import pytest

from ava.ask.holdings_reader import HoldingsAsked, read_holdings
from ava.ask.router import HoldingWord
from ava.metadata.vocabulary import HoldingKind


@pytest.mark.parametrize(
    ("question", "shape"),
    [
        ("What is my net worth?", "net_worth"),
        ("Berapa kekayaan bersihku sekarang?", "net_worth"),
        ("How much do I owe?", "owed"),
        ("berapa utang saya", "owed"),
        ("total aset", "owned"),
        ("What are my holdings worth? List each one.", "list"),
        ("Sebutkan semua asetku dan nilainya.", "list"),
        ("aset saya?", "list"),
        ("Which of my holdings is worth the most?", "biggest"),
        ("aset yang paling berharga", "biggest"),
    ],
)
def test_a_question_of_known_words_has_its_shape(question: str, shape: str) -> None:
    asked = read_holdings(question)
    assert asked is not None and asked.shape == shape


@pytest.mark.parametrize(
    ("question", "holding"),
    [
        ("How much is my gold worth?", HoldingWord("gold", HoldingKind.GOLD)),
        ("emasku sekarang nilainya brp", HoldingWord("emas", HoldingKind.GOLD)),
        ("berapa tabungan emas saya", HoldingWord("tabungan emas", HoldingKind.GOLD)),
        ("Berapa total saham saya?", HoldingWord("saham", None)),
        ("How much is in my savings?", HoldingWord("savings", HoldingKind.SAVINGS)),
    ],
)
def test_one_holding_named_is_its_value(question: str, holding: HoldingWord) -> None:
    assert read_holdings(question) == HoldingsAsked("value", holding)


@pytest.mark.parametrize(
    "question",
    [
        "berapa emas dan saham saya",  # two holdings
        "What was my net worth at the end of October 2026?",  # a past day
        "harga emas hari ini?",  # a price
        "berapa cicilan saya",  # a monthly payment as often as what is owed
        "berapa dana saya",  # the DANA wallet, or a fund
        "How much are my dollars worth in rupiah?",  # a conversion
        "my net worth without my gold",  # a holding inside a total
        "total semua aset",  # a total and a list at once
        "berapa uang saya",  # money: owned, left, or spent
        "私の純資産っていくら？",  # Japanese is off (D154)
        "",
    ],
)
def test_a_question_with_a_word_code_can_t_place_has_no_reading(question: str) -> None:
    assert read_holdings(question) is None
