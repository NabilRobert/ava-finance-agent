"""A short payment asked about is a payment problem, amount and all (bug 202): "transfer
kurang 10rb gimana" was a draft of 10.000. Without a word that asks, it stays an entry the
person still confirms, and so do entries that only look alike. A payment checked with its
amount ("transfer 40rb kok belum aktif") is asked too, when a word asks or "not yet" follows
the amount; "udah bayar 50rb" only tells of one."""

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


# A payment asked about with its amount: asked, or "not yet" after the amount.
PAYMENT_CHECKS_WITH_AN_AMOUNT: list[str] = [
    "aku transfer 40rb kok belum aktif",
    "sudah bayar 40.000 belum masuk",
    "transfer 40rb belum dicek ya",
    "transfer 40rb udah diterima?",
    "bayar 40rb tadi pagi udah masuk belum",
    "i paid 40k, not active yet",
]
# Said with the amount, a payment only tells of it, before or after: an entry.
PAYMENTS_TOLD: list[str] = [
    "udah bayar 50rb",
    "sudah transfer 100rb",
    "barusan bayar 25rb",
    "i paid 50k",
    "50rb udah bayar",
    "transfer 40rb udah masuk",
    "transfer belum masuk 50rb",
    "gaji belum masuk 5jt",
    "dibayarin 30rb",
    # A "no" after the amount asks only of a payment check.
    "dibayarin 30rb tidak dikembalikan",
    "kelebihan bayar 5rb jangan dibalikin",
]


@pytest.mark.parametrize("text", PAYMENT_CHECKS_WITH_AN_AMOUNT)
def test_a_payment_asked_about_with_its_amount_is_a_payment_check(text: str) -> None:
    read = read_plan_message(text)
    assert read is not None
    assert [question.topic for question in read.questions] == [PlanTopic.PAYMENT_CHECK]


@pytest.mark.parametrize("text", PAYMENTS_TOLD)
def test_a_payment_told_with_its_amount_is_no_plan_question(text: str) -> None:
    assert read_plan_message(text) is None


def test_a_word_that_asks_alone_is_no_plan_question() -> None:
    assert read_plan_message("gimana") is None
