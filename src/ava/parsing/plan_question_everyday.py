"""Everyday money that only looks like the plan's (bug 207). Some plan words name
everyday things too: a wallet, card or pulsa ("+gopay"), phone data ("!kuota"), a person
("?istri"), a person's money ("duitku"). Beside a paying word, with nothing that names
the plan, they are what someone paid for or owes: "udah transfer gopay suami", "bayar
berapa kuota", "udah bayar ibu". A wallet said as a way to pay ("bayar pake gopay",
ways.txt) or a plan word or account beside them ("paket buat istri berapa") keeps the
question the plan's. A person's money asks only for money back ("uangku bisa
dikembalikan ga"), never about another topic ("duitku kemana tiap bulan").
"""

import re
from typing import Final

from ava.ask.plain_tokens import Token, tokens_of
from ava.parsing.plan_question_lexicon import (
    MONEY_THING,
    PLAN_LEXICON,
    PlanPhrase,
    PlanTopic,
    meaning_of,
)
from ava.parsing.plan_question_money import phrases_of

WORD: Final = re.compile(r"[\w'-]+")
WAY_WORDS: Final = frozenset(phrase[0] for phrase in phrases_of("ways"))
# A marked word of these cases names an everyday thing as well as the plan's: a way to
# pay, a person to pay for, and phone data (bare "kuota", which limits' cases spell out).
EVERYDAY_CASES: Final = frozenset(
    {
        (PlanTopic.HOW_TO_PAY, "methods"),
        (PlanTopic.SHARING, "for_someone"),
        (PlanTopic.LIMITS, None),
    }
)
WAY_TO_PAY: Final = (PlanTopic.HOW_TO_PAY, "methods")
PAYING_TOPICS: Final = frozenset(
    {
        PlanTopic.PAYMENT_CHECK,
        PlanTopic.PAYMENT_PROBLEM,
        PlanTopic.PRICE,
        PlanTopic.HOW_TO_PAY,
        PlanTopic.MONEY_BACK,
    }
)
MONEY_REQUEST: Final = (PlanTopic.SAFETY, "money_request")
# How many words a wallet's name runs to after a way word ("kartu kredit").
LONGEST_WAY: Final = 2


def is_everyday_money(text: str, tokens: list[Token]) -> bool:
    """Whether `tokens` of `text` pay for an everyday thing, or ask about a person's money
    beside a topic other than money back."""
    phrases = [meaning_of(token) for token in tokens if token.role == "plan_topic"]
    if _holds_a_persons_money(tokens) and any(p.topic is not PlanTopic.MONEY_BACK for p in phrases):
        return True
    if _names_the_plan(tokens, phrases):
        return False
    everyday = [phrase for phrase in phrases if _is_everyday(phrase, text)]
    return bool(everyday) and any(_pays(phrase) for phrase in phrases if phrase not in everyday)


def _holds_a_persons_money(tokens: list[Token]) -> bool:
    return any(token.role == "plan_thing" and token.value == MONEY_THING for token in tokens)


def _names_the_plan(tokens: list[Token], phrases: list[PlanPhrase]) -> bool:
    if any(token.role == "plan_word" for token in tokens):
        return True
    if any(token.role == "plan_thing" and token.value != MONEY_THING for token in tokens):
        return True
    return any(phrase.names_the_plan for phrase in phrases)


def _is_everyday(phrase: PlanPhrase, text: str) -> bool:
    is_marked = phrase.needs_plan_word or phrase.needs_company or phrase.needs_plan_word_or_asking
    if not is_marked or (phrase.topic, phrase.detail) not in EVERYDAY_CASES:
        return False
    return (phrase.topic, phrase.detail) != WAY_TO_PAY or not _says_a_way_to_pay(text)


def _pays(phrase: PlanPhrase) -> bool:
    return phrase.topic in PAYING_TOPICS or (phrase.topic, phrase.detail) == MONEY_REQUEST


def _says_a_way_to_pay(text: str) -> bool:
    """Whether a wallet or card comes right after a way word: "bayar pake gopay"."""
    words = WORD.findall(text.lower())
    for at, word in enumerate(words):
        if word in WAY_WORDS and _is_a_way_to_pay_at(words, at + 1):
            return True
    return False


def _is_a_way_to_pay_at(words: list[str], start: int) -> bool:
    for size in range(1, LONGEST_WAY + 1):
        said = tokens_of(" ".join(words[start : start + size]), PLAN_LEXICON)
        if said and len(said) == 1 and said[0].role == "plan_topic":
            meaning = meaning_of(said[0])
            if (meaning.topic, meaning.detail) == WAY_TO_PAY:
                return True
    return False
