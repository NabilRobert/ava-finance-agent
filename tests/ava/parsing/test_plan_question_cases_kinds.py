"""Kinds of plan question a first try sent to the model (D147): is it safe to transfer here,
paying with an e-wallet, a wrong amount, the data after a plan ends, a group discount and two
people on one account; and a limit's "berapa", which asks the limit, not the price. Beside
them, entries and money questions that look alike, which the reader leaves alone. Indonesian
first. Every sentence is made up."""

import pytest

from ava.parsing.plan_questions import PlanMessage, PlanQuestion, PlanTopic, read_plan_message

T = PlanTopic

KINDS: list[tuple[str, PlanTopic, tuple[str, ...]]] = [
    ("aman ga sih transfer ke sini", T.SAFETY, ("real_account",)),
    ("tf ke sini aman ga", T.SAFETY, ("real_account",)),
    ("aman ga bayar ke rekening ini", T.SAFETY, ("real_account",)),
    ("is it safe to transfer here", T.SAFETY, ("real_account",)),
    ("bayarnya bisa pake gopay ga", T.HOW_TO_PAY, ("methods",)),
    ("bayarnya bisa pake ovo?", T.HOW_TO_PAY, ("methods",)),
    ("can i pay with gopay", T.HOW_TO_PAY, ("methods",)),
    ("salah transfer kelebihan 20rb gmn", T.PAYMENT_PROBLEM, ("wrong_amount",)),
    ("tf kelebihan rp20.000 gimana", T.PAYMENT_PROBLEM, ("wrong_amount",)),
    ("tf kelebihan 20000 gmn", T.PAYMENT_PROBLEM, ("wrong_amount",)),
    ("salah nominal transfer", T.PAYMENT_PROBLEM, ("wrong_amount",)),
    ("kelebihan transfer kak", T.PAYMENT_PROBLEM, ("wrong_amount",)),
    ("i paid too much", T.PAYMENT_PROBLEM, ("wrong_amount",)),
    ("kalo ga diperpanjang datanya ilang ga", T.PLAN_END, ("what_happens",)),
    ("kalau tidak diperpanjang data hilang?", T.PLAN_END, ("what_happens",)),
    ("what happens to my data if i dont renew", T.PLAN_END, ("what_happens",)),
    ("ada diskon ga buat pelajar", T.PROMO, ("code",)),
    ("ada diskon mahasiswa?", T.PROMO, ("code",)),
    ("is there a student discount", T.PROMO, ("code",)),
    ("satu akun bisa dipake berdua sama istri", T.SHARING, ("how_many",)),
    ("akun dipake berdua bisa ga", T.SHARING, ("how_many",)),
    ("can two people share one account", T.SHARING, ("how_many",)),
    ("kuota foto pribadi berapa", T.LIMITS, ()),
    ("batas tanya gratis berapa", T.LIMITS, ()),
]

LEFT_ALONE: list[str] = [
    "transfer ke istri 200rb",
    "kelebihan bayar parkir 5rb",
    "transfer 20rb",
    "tf ke ibu 100rb",
    "topup gopay 100rb",
    "pelajar 20rb",
    "kuota internet 50rb",
    "bayar kos berdua sama istri 2jt",
]


@pytest.mark.parametrize(("text", "topic", "details"), KINDS)
def test_a_kind_the_first_try_missed_is_read_with_its_case(
    text: str, topic: PlanTopic, details: tuple[str, ...]
) -> None:
    assert read_plan_message(text) == PlanMessage((PlanQuestion(topic, None, details),))


@pytest.mark.parametrize("text", LEFT_ALONE)
def test_an_entry_or_money_message_that_looks_alike_is_not_a_plan_question(text: str) -> None:
    assert read_plan_message(text) is None
