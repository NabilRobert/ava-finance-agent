"""How the phrases of a plan message become its questions (D147). The reader
(plan_questions.py) finds the phrases; this groups them: one question per topic, a topic
that yields to another asked beside it left out, and the menu when it would be too much.
"""

from collections.abc import Iterator
from dataclasses import dataclass
from typing import Final

from ava.parsing.plan_question_lexicon import PlanPhrase, PlanTopic

# R21 (D147): at most two answers to one message; more is the menu, not a wall of text.
MOST_ANSWERS: Final = 2


@dataclass(frozen=True)
class PlanQuestion:
    topic: PlanTopic
    months: int | None  # the length as said ("3 bulan" is 3, "setahun" 12); None: not said
    details: tuple[str, ...] = ()  # the cases asked ("discount"); empty: the topic in general


@dataclass(frozen=True)
class PlanMessage:
    """What a plan message asks, in the order asked: one or two questions, or none, which
    means it names the plan and asks nothing the reader knows, so the menu is the answer."""

    questions: tuple[PlanQuestion, ...]

    @property
    def is_menu(self) -> bool:
        return not self.questions


MENU: Final = PlanMessage(())

# A topic left out when one it yields to is asked too: "udah bayar tp masih gratis" asks
# whether the payment was checked, not about two accounts (one_account's paid_not_active), and
# "diingetin ga kalo mau abis" asks about the reminder, not the plan's end.
YIELDS_TO: Final = {
    PlanTopic.ONE_ACCOUNT: frozenset({PlanTopic.PAYMENT_CHECK}),
    PlanTopic.FREE_MONTH: frozenset({PlanTopic.PAYMENT_CHECK}),  # "masih gratis" there too
    PlanTopic.PLAN_END: frozenset({PlanTopic.REMINDERS}),
    # A payment problem's answer covers its check and its money back: "udah tf tp blm
    # daftar", "tf nya kelebihan bisa dibalikin?".
    PlanTopic.PAYMENT_CHECK: frozenset({PlanTopic.PAYMENT_PROBLEM}),
    PlanTopic.MONEY_BACK: frozenset({PlanTopic.PAYMENT_PROBLEM}),
}
# Topics that, said only by marked words ("bayar", "dapet apa"), carry another one asked
# beside them: in "bayarnya dicicil bisa ga" the question is paying in parts, and in "kalo
# ajak temen dapet apa" the invite reward. "cara bayar" asks how to pay, so it stays.
CARRIERS: Final = frozenset({PlanTopic.HOW_TO_PAY, PlanTopic.ABOUT})


def grouped(phrases: list[PlanPhrase]) -> PlanMessage:
    """One question per topic, in the order asked, each with the cases named: two cases of
    one topic are both answered, three or more get the topic's general answer. More than
    MOST_ANSWERS lines in all is the menu (R21)."""
    asked = {phrase.topic for phrase in phrases}
    phrases = [phrase for phrase in phrases if not _yields(phrase.topic, phrases, asked)]
    topics = list(dict.fromkeys(phrase.topic for phrase in phrases))
    questions = tuple(PlanQuestion(topic, None, _details(phrases, topic)) for topic in topics)
    lines = sum(max(len(question.details), 1) for question in questions)
    return MENU if lines > MOST_ANSWERS else PlanMessage(questions)


def _yields(topic: PlanTopic, phrases: list[PlanPhrase], asked: set[PlanTopic]) -> bool:
    if YIELDS_TO.get(topic, frozenset()) & asked:
        return True
    if topic not in CARRIERS or len(asked) == 1:
        return False
    said = [phrase for phrase in phrases if phrase.topic is topic]
    return all(_is_marked(phrase) for phrase in said)


def _is_marked(phrase: PlanPhrase) -> bool:
    return phrase.needs_company or phrase.needs_plan_word or phrase.needs_plan_word_or_asking


def _details(phrases: list[PlanPhrase], topic: PlanTopic) -> tuple[str, ...]:
    named = tuple(dict.fromkeys(_details_of(phrases, topic)))
    return named if len(named) <= MOST_ANSWERS else ()


def _details_of(phrases: list[PlanPhrase], topic: PlanTopic) -> Iterator[str]:
    for phrase in phrases:
        if phrase.topic is topic and phrase.detail is not None:
            yield phrase.detail
