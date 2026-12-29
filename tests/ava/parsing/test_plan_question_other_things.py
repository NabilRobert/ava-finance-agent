"""Another thing's package, subscription or account is no plan question
(plan_question_names.py): a name right beside a plan word says whose it is ("paket lebaran",
"langganan gopay", "my gopay account"). The names come from names.txt, so a new one is
tested as soon as it is added. Every message is made up."""

from itertools import product

import pytest

from ava.parsing.plan_question_lexicon import word_lines
from ava.parsing.plan_questions import PlanTopic, read_plan_message

T = PlanTopic
# The plan words and things a name may stand beside, in each language's order: Indonesian
# says the name after ("paket lebaran"), English before ("gopay subscription").
PLAN_WORDS = {
    "id": ["paket", "paketnya", "langganan", "akun", "akunku"],
    "en": ["plan", "subscription", "account"],
}
FRAMES = {
    "id": [
        "bayar {plan} {name}",
        "beli {plan} {name} berapa",
        "{plan} {name} kemarin",
        "{plan} {name} gimana?",
    ],
    "en": ["my {name} {plan}", "how do i pay my {name} {plan}?", "{name} {plan} renew"],
}


def messages_of(language: str) -> list[str]:
    names = word_lines(language, "names") + word_lines("id", "names")
    return [
        frame.format(plan=plan, name=name)
        for frame, plan, name in product(FRAMES[language], PLAN_WORDS[language], names)
    ]


@pytest.mark.parametrize("language", ["id", "en"])
def test_a_name_beside_a_plan_word_is_another_things_plan(language: str) -> None:
    read_as_plan = [text for text in messages_of(language) if read_plan_message(text) is not None]
    assert read_as_plan == []


@pytest.mark.parametrize(
    ("message", "topic"),
    [
        ("bayar paket pake gopay bisa?", T.HOW_TO_PAY),
        ("langganan bisa bayar gopay?", T.HOW_TO_PAY),
        ("ada promo natal?", T.PROMO),
        ("paket pribadi berapa", T.PRICE),
        ("akun istri bisa?", T.SHARING),
    ],
)
def test_a_name_apart_from_the_plan_word_keeps_its_topic(message: str, topic: PlanTopic) -> None:
    read = read_plan_message(message)
    assert read is not None
    assert [question.topic for question in read.questions] == [topic]
