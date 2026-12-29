"""A short payment asked about is a payment problem, amount and all (bug 202): "transfer
kurang 10rb gimana" was a draft of 10.000. Without a word that asks, it stays an entry the
person still confirms, and so do entries that only look alike."""

import pytest

from ava.parsing.plan_questions import PlanMessage, PlanQuestion, PlanTopic, read_plan_message

WRONG_AMOUNT = PlanMessage((PlanQuestion(PlanTopic.PAYMENT_PROBLEM, None, ("wrong_amount",)),))

ASKED: list[str] = [
    "transfer kurang 10rb gimana",
    "tf kurang 10rb gmn",
    "bayar kurang 5rb gimana dong",
    "kurang transfer 15rb harus gimana",
    "transfer kurang gimana",
    "I paid 5k less, what now",
    "i transferred 5k less than the price what should i do",
]

STAYS_AN_ENTRY: list[str] = [
    "transfer kurang 10rb",
    "bayar kurang 5rb",
    "paid 5k less",
    "makan apa ya 20rb",
    "beli pulsa kurang 5rb",
    "bayar utang kurang 50rb",
    "bayar utang kurang 50rb gimana",
    "kopi 25rb gimana",
]


@pytest.mark.parametrize("text", ASKED)
def test_a_short_payment_asked_about_is_a_wrong_amount_question(text: str) -> None:
    assert read_plan_message(text) == WRONG_AMOUNT


@pytest.mark.parametrize("text", STAYS_AN_ENTRY)
def test_a_short_payment_or_look_alike_that_asks_nothing_is_no_plan_question(text: str) -> None:
    assert read_plan_message(text) is None


def test_a_word_that_asks_alone_is_no_plan_question() -> None:
    assert read_plan_message("gimana") is None
