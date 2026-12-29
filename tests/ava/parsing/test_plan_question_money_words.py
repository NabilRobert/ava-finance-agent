"""Money words first (bug 207): "habis", "sisa", "keluar" or "spent" ask about spending
unless a word beside them can only mean the plan (paket, langganan, Pribadi, kuota, jatah,
masa aktif, Yosan's things). Every message is made up."""

from itertools import product

import pytest

from ava.parsing.plan_question_lexicon import LANGUAGES, word_lines
from ava.parsing.plan_questions import MENU, PlanTopic, read_plan_message

T = PlanTopic
CALENDAR_PERIODS = {period for language in LANGUAGES for period in word_lines(language, "calendar")}

# The grid: every money word with every asking word, period and small word, in four orders.
# Each list holds "" so a part may be left out. Words the reader treats alike are said once:
# "brapa" asks as "brp" does, and "sih" and "kak" are small words as "ya" is.
Grid = dict[str, list[str]]
INDONESIAN: Grid = {
    "money": [
        "habis",
        "abis",
        "sisa",
        "sisanya",
        "keluar",
        "keluarnya",
        "kepake",
        "kepakai",
        "terpakai",
        "total",
        "totalnya",
        "udah abis",
        "sudah habis",
        "udh abis",
        "habis buat",
        "abis buat",
        "pengeluaran",
    ],
    "ask": ["berapa", "brp", "berapaan", ""],
    "period": [
        "hari ini",
        "bulan ini",
        "minggu ini",
        "sebulan",
        "seminggu",
        "3 bulan",
        "tahun ini",
        "kemarin",
        "setahun",
        "",
    ],
    "small": ["ya", "aku", "ga", ""],
}
ENGLISH: Grid = {
    "money": [
        "spent",
        "spend",
        "left",
        "have left",
        "is left",
        "ran out",
        "used",
        "used up",
        "total",
        "went out",
    ],
    "ask": ["how much", ""],
    "period": ["today", "this month", "this week", "a month", "3 months", "last month", ""],
    "small": ["so far", "huh", "my", "?", ""],
}
# Paying words read as a record beside a calendar period ("bayar berapa bulan ini"), where a
# plan's length would be "sebulan"; and "berapa" beside a payment made asks an amount.
PAID_INDONESIAN: Grid = {
    "money": [
        "bayar",
        "udah bayar",
        "transfer",
        "tf",
        "udah tf",
        "cicilan",
        "nyicil",
        "tagihan",
        "stop",
        "berhenti",
    ],
    "ask": ["berapa", "brp", "berapaan", ""],
    "period": ["hari ini", "kemarin", "minggu ini", "bulan ini", "bulan lalu", "tahun ini"],
    "small": ["ya", "aku", "ga", ""],
}
PAID_ENGLISH: Grid = {
    "money": ["paid", "pay", "transferred", "sent"],
    "ask": ["how much", ""],
    "period": ["today", "yesterday", "this week", "this month", "last month"],
    "small": ["so far", "my", "?", ""],
}
ORDERS = [
    ("money", "ask", "period", "small"),
    ("ask", "money", "period", "small"),
    ("period", "money", "ask", "small"),
    ("money", "period", "ask", "small"),
]

# Questions that name the plan beside a money word, which are still read.
STILL_READ: list[tuple[str, PlanTopic, int | None]] = [
    ("paketku udah abis", T.PLAN_END, None),
    ("sisa kuota tanya berapa", T.LIMITS, None),
    ("langganan abis kapan", T.STATUS, None),
    ("masa aktif sisa berapa hari", T.STATUS, None),
    ("sisa pertanyaan hangus gak", T.LIMITS, None),
    ("langsung aktif gak abis bayar", T.START_DAY, None),
    ("3 bulan brp", T.PRICE, 3),
    ("bayar berapa sebulan", T.PRICE, 1),
    ("berapa lama dicek", T.PAYMENT_CHECK, None),
    ("barusan transfer kak tolong dicek", T.PAYMENT_CHECK, None),
    ("kemarin yosan error, harinya diganti?", T.DOWNTIME, None),
]

# Plan questions said with a money word and nothing that only means the plan: the model
# answers them, except right after a plan answer (tests/bot/test_plan_follow_ups.py).
LEFT_TO_THE_MODEL: list[str] = [
    "refund sisa bulan bisa?",
    "kapan diingatkan sebelum habis",
    "kalo udah abis?",
    "udah abis gimana",
]
# Right after a plan answer these still ask about money: a "berapa" or a calendar period.
STILL_MONEY_AFTER_AN_ANSWER: list[str] = [
    "abis berapa bulan ini",
    "udah abis brp",
    "sisa brp hari ini",
    "berapa bulan ini",
    "udah bayar brp sebulan",
]


# "berapa" beside a topic but the price asks an amount of money, with no calendar period.
AMOUNTS: list[str] = ["udah bayar brp", "transfer berapa", "cicilan berapa", "udah tf brp ya"]


def messages_of(grid: Grid, money_word: str) -> list[str]:
    said: dict[str, None] = {}  # in order, each once
    parts_of = {**grid, "money": [money_word]}
    for order in ORDERS:
        for parts in product(*(parts_of[part] for part in order)):
            text = " ".join(part for part in parts if part).replace(" ?", "?")
            if text:
                said[text] = None
    return list(said)


def asked_or_dated(grid: Grid, money_word: str) -> list[str]:
    """The grid's messages with a word that asks how much or a calendar period: the ones
    still about money right after a plan answer ("kalo udah abis?" alone may be the plan's)."""
    asked = {**grid, "ask": [word for word in grid["ask"] if word]}
    dated = {**grid, "period": [period for period in grid["period"] if period in CALENDAR_PERIODS]}
    return list(dict.fromkeys(messages_of(asked, money_word) + messages_of(dated, money_word)))


MONEY_WORDS: list[tuple[Grid, str]] = [
    (grid, money_word)
    for grid in (INDONESIAN, ENGLISH, PAID_INDONESIAN, PAID_ENGLISH)
    for money_word in grid["money"]
]


@pytest.mark.parametrize(("grid", "money_word"), MONEY_WORDS, ids=[word for _, word in MONEY_WORDS])
def test_spending_or_what_is_left_is_never_a_plan_question(grid: Grid, money_word: str) -> None:
    said = messages_of(grid, money_word)
    assert [text for text in said if read_plan_message(text) is not None] == []


@pytest.mark.parametrize(("text", "topic", "months"), STILL_READ)
def test_a_money_word_beside_the_plan_is_still_read(
    text: str, topic: PlanTopic, months: int | None
) -> None:
    message = read_plan_message(text)
    assert message is not None and len(message.questions) == 1
    assert (message.questions[0].topic, message.questions[0].months) == (topic, months)


@pytest.mark.parametrize("text", LEFT_TO_THE_MODEL)
def test_a_plan_question_with_only_a_money_word_is_left_to_the_model(text: str) -> None:
    assert read_plan_message(text) is None
    assert read_plan_message(text, is_after_a_plan_answer=True) is not None


@pytest.mark.parametrize(("grid", "money_word"), MONEY_WORDS, ids=[word for _, word in MONEY_WORDS])
def test_after_an_answer_spending_with_an_amount_or_a_date_is_no_plan_question(
    grid: Grid, money_word: str
) -> None:
    said = asked_or_dated(grid, money_word)
    read = [text for text in said if read_plan_message(text, is_after_a_plan_answer=True)]
    assert read == []


@pytest.mark.parametrize("text", STILL_MONEY_AFTER_AN_ANSWER)
def test_after_an_answer_berapa_or_a_date_keeps_a_money_word_about_money(text: str) -> None:
    assert read_plan_message(text, is_after_a_plan_answer=True) is None


def test_a_clear_name_beside_a_money_word_and_an_unknown_word_gets_the_menu() -> None:
    assert read_plan_message("paket pribadi abis gimana dong bestie") == MENU


@pytest.mark.parametrize("text", AMOUNTS)
def test_berapa_beside_a_payment_asks_an_amount_of_money(text: str) -> None:
    assert read_plan_message(text) is None
