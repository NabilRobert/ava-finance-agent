"""The message right after a plan answer (D147): a pick from the menu, a follow-up (R22) or
thanks, read against what the chat remembers for FOLLOW_UP_SECONDS. Every sentence is made
up."""

import pytest

from ava.parsing.plan_questions import PlanQuestion, PlanTopic
from bot.language import Language
from bot.plan_answers import texts_for
from bot.plan_follow_ups import AfterPlan, picked_topic, read_after_plan
from bot.plan_memory import FOLLOW_UP_SECONDS, LastPlanAnswer, PlanMemory

T = PlanTopic
MENU_SHOWN = LastPlanAnswer(None, 0.0)
PRICE_ANSWERED = LastPlanAnswer(T.PRICE, 0.0)


def test_the_last_answer_lasts_one_message() -> None:
    memory = PlanMemory()
    memory.keep("someone", T.PRICE, now=0.0)
    assert memory.take("someone", now=1.0) == LastPlanAnswer(T.PRICE, 0.0)
    assert memory.take("someone", now=2.0) is None


def test_the_last_answer_is_forgotten_after_the_follow_up_time() -> None:
    memory = PlanMemory()
    memory.keep("someone", T.PRICE, now=0.0)
    assert memory.take("someone", now=FOLLOW_UP_SECONDS + 1.0) is None


@pytest.mark.parametrize(
    ("language", "text", "topic"),
    [
        ("id", "1", T.PRICE),
        ("id", "4.", T.HOW_TO_PAY),
        ("id", "Cara bayar?", T.HOW_TO_PAY),
        ("en", "money back", T.MONEY_BACK),
        ("ja", "わたしのプラン", T.STATUS),
    ],
)
def test_after_the_menu_its_number_or_label_picks_a_topic(
    language: Language, text: str, topic: PlanTopic
) -> None:
    assert picked_topic(text, texts_for(language).menu) is topic


@pytest.mark.parametrize("text", ["9", "0", "12", "harga paket 3 bulan"])
def test_after_the_menu_anything_else_is_no_pick(text: str) -> None:
    assert read_after_plan(MENU_SHOWN, text, texts_for("id").menu) is None


def test_after_an_answer_a_number_is_no_pick() -> None:
    assert read_after_plan(PRICE_ANSWERED, "4", texts_for("id").menu) is None


@pytest.mark.parametrize(
    ("last", "text", "question"),
    [
        (T.PRICE, "kalau 6 bulan?", PlanQuestion(T.PRICE, 6)),
        (T.RENEW, "yang 1 tahun?", PlanQuestion(T.RENEW, 12)),
        (T.STATUS, "klo setahun", PlanQuestion(T.PRICE, 12)),
        (T.MONEY_BACK, "terus gimana?", PlanQuestion(T.MONEY_BACK, None)),
        (T.PRICE, "what about 3 months?", PlanQuestion(T.PRICE, 3)),
        (T.PRICE, "じゃあ6ヶ月は？", PlanQuestion(T.PRICE, 6)),
    ],
)
def test_a_follow_up_asks_again_with_its_length_or_the_same_topic(
    last: PlanTopic, text: str, question: PlanQuestion
) -> None:
    after = read_after_plan(LastPlanAnswer(last, 0.0), text, texts_for("id").menu)
    assert after == AfterPlan(question, is_picked=False)


@pytest.mark.parametrize(
    "text", ["makasih kak", "oke sip", "thanks!", "ありがとう", "\uff4f\uff4b\n"]
)
def test_thanks_after_a_plan_answer_is_thanks(text: str) -> None:
    after = read_after_plan(PRICE_ANSWERED, text, texts_for("id").menu)
    assert after == AfterPlan(None, is_picked=False)


@pytest.mark.parametrize("text", ["kopi 20rb", "6", "kalau 50rb", "halo"])
def test_anything_else_after_a_plan_answer_goes_on_as_usual(text: str) -> None:
    assert read_after_plan(PRICE_ANSWERED, text, texts_for("id").menu) is None


# Right after a plan answer a money word may mean the plan (bug 207); at any other time it is
# about spending, and the message goes on to the model.
MONEY_WORD_AFTER_AN_ANSWER: list[tuple[str, PlanTopic]] = [
    ("kalo udah abis?", T.PLAN_END),
    ("udah abis terus gimana", T.PLAN_END),
    ("nanti diingetin ga kalo mau abis", T.REMINDERS),
]


@pytest.mark.parametrize(("text", "topic"), MONEY_WORD_AFTER_AN_ANSWER)
def test_right_after_an_answer_a_money_word_may_ask_about_the_plan(
    text: str, topic: PlanTopic
) -> None:
    after = read_after_plan(PRICE_ANSWERED, text, texts_for("id").menu)
    assert after is not None and after.question is not None
    assert after.question.topic is topic


def test_after_an_answer_spending_with_two_readings_goes_on_as_before() -> None:
    assert read_after_plan(PRICE_ANSWERED, "abis berapa bulan ini", texts_for("id").menu) is None
