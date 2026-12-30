"""An age, a stage or a thing's year is no money (bugs 230, 231, parsing/money_numbers.py).
Every message is made up."""

import pytest

from ava.parsing.amount import AmbiguityReason
from ava.parsing.message import AmbiguousEntry, ParsedEntry, read_message


@pytest.mark.parametrize(
    "message",
    [
        "umurku 47 dan aku capek berharap",
        "anak ke 3 sakit lagi aku capek",
        "semester 5 dan aku stres banget sama kuliah",
        "udah 6 taun kerja di sini",
    ],
)
def test_a_small_number_beside_an_age_or_stage_word_is_no_money(message: str) -> None:
    assert read_message(message) is None  # no "Rp47 or Rp47.000?": Ask reads it


@pytest.mark.parametrize(
    ("message", "amount"),
    [("bayar semester 5000000", 5_000_000), ("kelas 3 bayar spp 500rb", 500_000)],
)
def test_a_fee_beside_a_stage_word_stays_the_entry(message: str, amount: int) -> None:
    entry = read_message(message)
    assert isinstance(entry, ParsedEntry)
    assert entry.amount_minor == amount


@pytest.mark.parametrize(
    ("message", "amount"),
    [("xenia 2018 taksiran 120jt", 120_000_000), ("120jt xenia 2018", 120_000_000)],
)
def test_a_year_beside_the_one_priced_amount_is_the_things_year(message: str, amount: int) -> None:
    entry = read_message(message)
    assert isinstance(entry, ParsedEntry)
    assert entry.amount_minor == amount


@pytest.mark.parametrize(
    "message",
    ["parkir 2000 bensin 20rb", "servis motor 2024 300rb", "iphone 15 2019 10jt"],
)
def test_a_round_hundred_a_year_right_before_shorthand_or_a_third_number_asks(
    message: str,
) -> None:
    entry = read_message(message)
    assert isinstance(entry, AmbiguousEntry)
    assert entry.ambiguity.reason == AmbiguityReason.SEVERAL_AMOUNTS
