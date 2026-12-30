"""With plans on, saving tips and the other answers by code that go live with them never get a
plan line (bug 249): the bot reads every message as a plan question first
(bot/plan_messages.py: reply_about_plan). "gimana biar hemat" got the plan-price line, since
"biar hemat" stood alone as a plan question about the best length. Every message is made up."""

from itertools import product

import pytest

from ava.parsing.payment_words import read_payment_text
from ava.parsing.plan_questions import read_plan_message
from ava.parsing.plan_words import is_plan_word

from .test_money_choice import CHOICES_EN, CHOICES_ID, THINGS_EN, THINGS_ID
from .test_recipe_where_reading import ID_ENDINGS, ID_ROSE, ID_WHERE, ID_WHY
from .test_saving_tips import ASKS_FOR_TIPS
from .test_saving_tips_wordings import ASKS_WITH_WORDS_AROUND

# "mahasiswa" stands alone as a plan question about the student price (promo.txt), and
# vouches for "biar hemat" beside it. Kept as it is: "mahasiswa ada?" asks about the plan.
STUDENT_ASKING_HOW_TO_SAVE = "aku mahasiswa, gimana biar hemat"
TIPS = [
    message
    for message in [*ASKS_FOR_TIPS, *ASKS_WITH_WORDS_AROUND]
    if message != STUDENT_ASKING_HOW_TO_SAVE
]
WHY_AND_WHERE = [
    *(f"{why} {rose}{ending}" for why, rose, ending in product(ID_WHY, ID_ROSE, ID_ENDINGS)),
    *ID_WHERE,
]
# Ways to pay Yosan too (how_to_pay.txt): "crypto or cash?" and "is it safe to buy bitcoin"
# still read as plan questions, kept apart as bug 250, since "bisa bayar pake crypto?" asks
# about paying for the plan.
PAYMENT_WAY_THINGS = frozenset({"crypto", "bitcoin", "a credit card"})


def _money_choices() -> list[str]:
    filled: list[str] = []
    for choices, things in ((CHOICES_ID, THINGS_ID), (CHOICES_EN, THINGS_EN)):
        for choice, thing in product(choices, things):
            if thing not in PAYMENT_WAY_THINGS:
                filled.append(choice.format(thing))
    return filled


MONEY_CHOICES = _money_choices()
# Still plan questions: a plan word or a length stands beside the saving word.
PLAN_QUESTIONS = [
    "paket mana yang paling hemat",
    "ambil berapa bulan biar hemat",
    "yang paling hemat berapa bulan",
    "paket 6 bulan lebih hemat ga",
    "mending berapa bulan biar hemat",
]


def _gets_a_plan_line(message: str) -> bool:
    """What reply_about_plan answers before any other reader, with plans on."""
    is_payment = read_payment_text(message) == "only"
    return is_plan_word(message) or is_payment or read_plan_message(message) is not None


@pytest.mark.parametrize("message", TIPS)
def test_a_saving_tips_ask_gets_no_plan_line_with_plans_on(message: str) -> None:
    assert not _gets_a_plan_line(message)


@pytest.mark.parametrize(
    "message", ["aku pengen lebih hemat, gimana caranya", "biar hemat gimana ya"]
)
def test_a_saving_word_with_no_plan_word_is_no_plan_question(message: str) -> None:
    assert read_plan_message(message) is None


@pytest.mark.parametrize("message", WHY_AND_WHERE)
def test_a_why_or_where_question_gets_no_plan_line_with_plans_on(message: str) -> None:
    assert not _gets_a_plan_line(message)


@pytest.mark.parametrize("message", MONEY_CHOICES)
def test_a_money_choice_gets_no_plan_line_with_plans_on(message: str) -> None:
    assert not _gets_a_plan_line(message)


@pytest.mark.parametrize("message", PLAN_QUESTIONS)
def test_a_saving_word_beside_a_plan_word_or_a_length_is_still_a_plan_question(
    message: str,
) -> None:
    assert read_plan_message(message) is not None
