"""An age or a stage is no money (bug 230, parsing/money_numbers.py).
Every message is made up."""

import pytest

from ava.parsing.message import ParsedEntry, read_message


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
