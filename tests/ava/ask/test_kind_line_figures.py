"""Figures win over stress, never over harm (bug 233, ask/figure_asks.py). Every message is
made up."""

import pytest

from ava.ask.kind_line import kind_line_for


@pytest.mark.parametrize(
    "message",
    [
        "kopi bulan ini naik ga, aku stres",
        "aku stres sama pengeluaranku bulan ini, naik ga sih",
        "aku stres, makan bulan ini habis berapa",
        "kenapa aku stres banget sama pengeluaran bulan ini",
    ],
)
def test_stress_beside_a_question_about_figures_gets_no_kind_line(message: str) -> None:
    assert kind_line_for(message) is None  # a reader or the model gives the figures


@pytest.mark.parametrize(
    ("message", "line"),
    [
        ("aku stres banget sama utang", "about_debt"),  # debt alone asks nothing
        ("aku stres banget", "plain"),
        # Why, when or a comparison beside a period alone asks about the feeling.
        ("kenapa hari ini aku stres banget", "plain"),
        ("kapan ya aku ga stres lagi bulan ini", "plain"),
        ("aku lebih stres bulan ini dibanding bulan lalu", "plain"),
        ("aku stres banget naik terus", "plain"),  # a rise of nothing named
        ("kopi bulan ini naik ga, pengen mati aja", "plain"),  # harm always gets it
    ],
)
def test_stress_that_asks_nothing_and_harm_keep_the_kind_line(message: str, line: str) -> None:
    assert kind_line_for(message) == line
