"""A holding word takes a message only when the message is a holding (bugs 225, 226,
parsing/holding_place.py). Every message is made up."""

import pytest

from ava.metadata.vocabulary import HoldingKind
from ava.parsing.holdings import ASK_KIND, HoldingRead, read_holding
from ava.parsing.message import ParsedEntry, read_message


@pytest.mark.parametrize(
    "message",
    [
        "ayahku baru wafat, rumah jadi sepi",
        "rumah sepi banget sekarang semua anak udah pergi",
        "mobil mogok lagi di tol, capek",
        "punya tanah tapi ga tau surat suratnya di mana sekarang",
    ],
)
def test_a_holding_word_in_a_sentence_with_no_amount_is_no_holding(message: str) -> None:
    assert read_holding(message) is None  # on to the entry route and Ask, no "write the amount"


@pytest.mark.parametrize(
    "message",
    [
        "deposito bca",
        "tanah warisan",
        "mobil avanza",
        "punya tanah di bogor",
        "aku punya emas antam",
    ],
)
def test_a_message_that_is_only_a_holding_stays_one(message: str) -> None:
    read = read_holding(message)
    assert isinstance(read, HoldingRead)
    assert read.amount_minor is None  # the draft asks for it


@pytest.mark.parametrize(
    ("message", "amount"),
    [
        ("kopi emas 20rb", 20_000),
        ("bantal sofa warna emas 45rb", 45_000),
        ("cat perak 85rb", 85_000),
        # Grams read too: still a purchase, never a holding of 2 grams (bug 226).
        ("gelang emas 2 gram 1,5jt", 1_500_000),
        ("kalung perak 10 gram 300rb", 300_000),
    ],
)
def test_a_gold_or_silver_word_inside_a_name_is_an_entry(message: str, amount: int) -> None:
    assert read_holding(message) is None
    entry = read_message(message)
    assert isinstance(entry, ParsedEntry)
    assert entry.amount_minor == amount


def test_gold_first_or_after_a_trade_word_keeps_its_reading() -> None:
    assert read_holding("beli emas 2jt") == ASK_KIND
    first = read_holding("emas 10 gram")
    assert isinstance(first, HoldingRead)
    assert (first.kind, first.amount_minor) == (HoldingKind.GOLD, 10_000)
