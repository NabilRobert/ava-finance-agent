"""Two lengths of the plan compared are a plan question; anything else beside two lengths is
not (parsing/plan_question_lengths.py). Every sentence is made up."""

import pytest

from ava.parsing.plan_questions import read_plan_message


@pytest.mark.parametrize(
    "message",
    [
        "cicilan 3 bulan atau 12 bulan lebih hemat mana",
        "kos lebih murah mana 3 bulan atau setahun",
        "beda pengeluaran 1 bulan sama 3 bulan",
        "mending 40rb 3 bulan atau 12 bulan",
    ],
)
def test_two_lengths_of_something_else_are_not_the_plans(message: str) -> None:
    assert read_plan_message(message) is None


def test_two_lengths_with_nothing_asked_are_no_plan_question() -> None:
    assert read_plan_message("3 bulan atau 12 bulan") is None


def test_a_comparing_word_alone_is_no_plan_question() -> None:
    assert read_plan_message("mending mana") is None
    assert read_plan_message("mending 3 bulan") is None
