"""A person's money is never what makes a money word the plan's (bug 207): "duitku abis",
"uangku habis?" and "sisa duitku kapan abis" ask about spending, in both readings, while
"uangku bisa dikembalikan ga" still asks for money back. Every message is made up."""

from itertools import product

import pytest

from ava.parsing.plan_questions import PlanTopic, read_plan_message

# Money as the subject, with its endings, beside every money word, period and small word,
# in both orders, with and without a question mark.
INDONESIAN_MONEY = ["duit", "uang", "saldo", "gaji", "tabungan", "budget", "dompet"]
INDONESIAN_ENDINGS = ["", "ku", "mu", "nya", " aku"]
INDONESIAN_MONEY_WORDS = [
    "habis",
    "abis",
    "udah abis",
    "sudah habis",
    "sisa",
    "sisanya",
    "keluar",
    "kepake",
    "terpakai",
    "total",
    "habis buat",
    "kapan abis",
]
ENGLISH_MONEY = ["money", "my money", "salary", "my salary", "balance", "my balance"]
ENGLISH_MONEY_WORDS = ["spent", "left", "ran out", "is left", "used up", "went out"]
PERIODS = {
    "id": ["", "bulan ini", "sebulan", "kemarin"],
    "en": ["", "this month", "a month", "yesterday"],
}
SMALL_WORDS = {"id": ["", "ya"], "en": ["", "so far"]}


def subjects() -> list[tuple[str, str]]:
    indonesian = [
        ("id", money + ending) for money, ending in product(INDONESIAN_MONEY, INDONESIAN_ENDINGS)
    ]
    return indonesian + [("en", money) for money in ENGLISH_MONEY]


def messages_about(language: str, subject: str) -> list[str]:
    money_words = INDONESIAN_MONEY_WORDS if language == "id" else ENGLISH_MONEY_WORDS
    said: dict[str, None] = {}
    for money_word, period, small, mark in product(
        money_words, PERIODS[language], SMALL_WORDS[language], ["", "?"]
    ):
        for first, second in ((subject, money_word), (money_word, subject)):
            words = [first, second, period, small]
            said[" ".join(word for word in words if word) + mark] = None
    return list(said)


SUBJECTS = subjects()


@pytest.mark.parametrize(
    ("language", "subject"), SUBJECTS, ids=[subject for _, subject in SUBJECTS]
)
def test_a_persons_money_beside_a_money_word_is_never_a_plan_question(
    language: str, subject: str
) -> None:
    said = messages_about(language, subject)
    read = [text for text in said if read_plan_message(text) is not None]
    read_after_an_answer = [
        text for text in said if read_plan_message(text, is_after_a_plan_answer=True) is not None
    ]
    assert (read, read_after_an_answer) == ([], [])


@pytest.mark.parametrize(
    "message",
    ["uangku bisa dikembalikan ga", "uangnya bisa balik ga", "kalo berhenti uangnya dikembaliin?"],
)
def test_a_persons_money_without_a_money_word_still_asks_for_it_back(message: str) -> None:
    read = read_plan_message(message)
    assert read is not None
    assert [question.topic for question in read.questions] == [PlanTopic.MONEY_BACK]


def test_right_after_an_answer_a_money_word_alone_may_still_ask_about_the_plan() -> None:
    read = read_plan_message("kalo udah abis?", is_after_a_plan_answer=True)
    assert read is not None
    assert [question.topic for question in read.questions] == [PlanTopic.PLAN_END]
