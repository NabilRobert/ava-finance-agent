"""Everyday money that only looks like the plan's (plan_question_everyday.py): a wallet,
pulsa, phone data or a person beside a paying word is what someone paid for or owes, and a
person's money asks only for money back. Every message is made up."""

from itertools import product

import pytest

from ava.parsing.plan_questions import PlanTopic, read_plan_message

T = PlanTopic
# Someone's bills and buys: who, what and what is done with it, in four orders.
WHO = ["", "suami", "istri", "ibu", "temen", "adik", "anak", "my wife", "mom"]
WHAT = [
    "paket data",
    "kuota internet",
    "kuota",
    "pulsa",
    "token listrik",
    "langganan spotify",
    "netflix",
    "gopay",
    "ovo",
    "saldo gopay",
    "bensin",
    "beras",
    "cicilan motor",
    "kontrakan",
    "gaji",
    "uang kas",
    "data plan",
    "phone credit",
    "gym membership",
    "rent",
]
DO = [
    "abis",
    "sisa berapa",
    "udah dibayar belum",
    "bayar berapa",
    "kapan bayar",
    "kemahalan ga",
    "naik ya",
    "total berapa",
    "keluar berapa",
    "belum dibayar",
    "udah transfer",
    "minta uang",
    "how much left",
    "ran out",
    "paid yet",
]


def messages_about(what: str) -> list[str]:
    said: dict[str, None] = {}
    for who, do in product(WHO, DO):
        for words in ([what, who, do], [do, what, who], [who, do, what], [do, who, what]):
            said[" ".join(word for word in words if word)] = None
    return list(said)


@pytest.mark.parametrize("what", WHAT)
def test_someones_bill_or_buy_is_never_a_plan_question(what: str) -> None:
    assert [text for text in messages_about(what) if read_plan_message(text) is not None] == []


@pytest.mark.parametrize(
    "message",
    [
        "udah transfer gopay suami",
        "udah transfer pulsa",
        "gopay kapan bayar",
        "bayar berapa kuota",
        "udah bayar ibu",
        "duitku kemana tiap bulan",
        "duitku kemana sampe kapan",
        "berapa duit kemana",
    ],
)
def test_everyday_money_is_no_plan_question(message: str) -> None:
    assert read_plan_message(message) is None
    assert read_plan_message(message, is_after_a_plan_answer=True) is None


@pytest.mark.parametrize(
    ("message", "topic"),
    [
        ("bisa bayar pake ovo", T.HOW_TO_PAY),
        ("bayar paket pake gopay bisa?", T.HOW_TO_PAY),
        ("bayarnya bisa pake gopay ga", T.HOW_TO_PAY),
        ("bisa gopay?", T.HOW_TO_PAY),
        ("kuota tanya", T.LIMITS),
        ("sisa kuota berapa", T.LIMITS),
        ("paket buat istri berapa", T.SHARING),
        ("istri aku boleh pake?", T.SHARING),
        ("uangku bisa dikembalikan ga", T.MONEY_BACK),
        ("paket pribadi berapa duit", T.PRICE),
        ("akun istri bayar berapa", T.SHARING),
        ("kuota tanya bayar berapa", T.LIMITS),
    ],
)
def test_a_way_to_pay_yosans_own_or_money_back_is_still_read(
    message: str, topic: PlanTopic
) -> None:
    read = read_plan_message(message)
    assert read is not None
    assert topic in [question.topic for question in read.questions]
