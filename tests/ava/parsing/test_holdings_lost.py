"""Holdings the parser lost or drafted as spending (bugs 242, 246). Every message is made up."""

import pytest

from ava.metadata.vocabulary import HoldingKind
from ava.parsing.holdings import ASK_KIND, HoldingRead, read_holding


def test_an_english_holding_in_millions_has_its_amount_and_a_clean_name() -> None:
    read = read_holding("I have 3 million in my Mandiri savings")  # bug 242
    assert isinstance(read, HoldingRead)
    assert (read.kind, read.amount_minor) == (HoldingKind.SAVINGS, 3_000_000)
    assert "million" not in read.name


def test_one_of_a_series_of_instalments_is_no_debt_held() -> None:
    assert read_holding("cicilan kulkas ke 3 dari 12, 400rb") is None  # bug 247


def test_an_instalment_without_a_series_place_is_still_a_debt() -> None:
    read = read_holding("cicilan motor 1jt")
    assert isinstance(read, HoldingRead) and read.kind == HoldingKind.LOAN


@pytest.mark.parametrize(
    "message",
    [
        "uang cash di brankas 3jt",
        "celengan kaleng isinya 200rb",
        "kebun warisan di garut nilainya 90jt",
        "I still owe my brother 500k",
        "kripto di indodax worth 2jt",
        "cc mandiri outstanding 2jt",
    ],
)
def test_a_value_or_balance_with_no_money_moved_asks_which_it_is(message: str) -> None:
    assert read_holding(message) == ASK_KIND  # bug 246: asks, never picks a side


@pytest.mark.parametrize(
    "message",
    [
        "tagihan cc outstanding 2jt dibayar",  # paid
        "beli hp nilainya 3jt",  # bought
        "net worth aku per 31 oktober berapa",  # asked
        "kebun nilainya besar",  # no amount
        "nasi box isinya ayam 35rb",  # something bought
        "nasi box isinya 35rb",  # food, though isinya stands right before the amount
        "hampers isinya 200rb",  # listed as bought, under Lainnya
        "hampers isinya kue 150rb",  # isinya not right before the amount
        "parcel isinya buah 250rb",
        "paket skincare isinya 3 botol 200rb",
        "makan enak worth it 80rb",  # "worth it" is no value
        "kerja worth it, makan 50rb",
        "worth it banget sepatunya 300rb",
        "kasih uang cash ke ibu 500rb",  # money given
        "uang cash buat pasar 100rb",  # money set aside for shopping
    ],
)
def test_a_value_word_beside_money_moved_bought_asked_or_no_amount_asks_nothing(
    message: str,
) -> None:
    assert read_holding(message) is None
