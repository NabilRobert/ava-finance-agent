"""Stress that names money itself goes to a reader or the model (bug 235, ask/figure_asks.py:
names_money); debt is no money here, and harm always gets the line. Every message is made up."""

import pytest

from ava.ask.kind_line import kind_line_for


@pytest.mark.parametrize(
    "message",
    [
        "aku stres, uangku abis di mana aja",
        "aku stres saldo tinggal dikit",
        "aku stres, tabunganku tinggal dikit",
        "aku depresi tiap bulan gajian ga cukup",
        "i'm so stressed about my spending",
    ],
)
def test_stress_beside_money_named_gets_no_kind_line_from_code(message: str) -> None:
    assert kind_line_for(message) is None


@pytest.mark.parametrize(
    ("message", "line"),
    [
        ("aku stres banget sama utang", "about_debt"),
        ("ga bisa bayar utang lagi", "about_debt"),  # the line's own phrase holds "bayar"
        ("tabungan aku ludes semua", "plain"),  # despair over lost savings is the line's own
        ("aku stres banget motor mogok terus", "plain"),  # a vehicle is no money
        ("pengen mati, uangku habis", "plain"),  # harm always
    ],
)
def test_debt_lost_savings_other_things_and_harm_keep_the_kind_line(
    message: str, line: str
) -> None:
    assert kind_line_for(message) == line
