"""Money words first (bug 207). "habis", "sisa", "keluar" or "spent" are about spending
before they are about the plan: "abis berapa bulan ini" asks what was spent, and "sisa brp
hari ini" what is left of the money. So a message with a money word is a plan question only
when a word in it can only mean the plan: a plan word, one of Yosan's things, or an own word
("kuota", "masa aktif"). A period beside a money word is then just a period, and a calendar
period ("bulan ini", "kemarin") counts as a money word: it points at a record of spending,
where a plan's length is "sebulan". Right after a plan answer the follow-up reader skips
this ("kalo udah abis?", bot/plan_follow_ups.py).

"berapa" is a money word too beside any topic but the price, unless the case counts or
lasts ("berapa lama dicek", "berapa akun"): "udah bayar brp" and "transfer berapa" ask an
amount of money, which the model answers. So does a price beside a payment already made:
"udah bayar brp sebulan", "cicilan berapa sebulan".

The words are in plan_question_words/<language>/money.txt and own_words.txt; a word may end
in "-nya", "-ku" or "-mu", as the tokens allow.
"""

import re
from typing import Final

from ava.ask.plain_tokens import LATIN_SUFFIXES, Token, normalized
from ava.parsing.plan_question_lexicon import LANGUAGES, PlanTopic, meaning_of, word_lines

WORD: Final = re.compile(r"\w+")
# Roles that can only mean the plan: "paket", "langganan", "akunku", "datanya".
OWN_ROLES: Final = frozenset({"plan_word", "plan_thing"})
# Cases that ask a count or a time, where "berapa" asks no amount of money.
COUNTING_CASES: Final = frozenset({"how_long", "how_many"})
# Topics about a payment already made, where a price asks what was paid.
PAID_TOPICS: Final = frozenset({PlanTopic.PAYMENT_CHECK, PlanTopic.PAYMENT_PROBLEM})


def phrases_of(name: str) -> frozenset[tuple[str, ...]]:
    """Every phrase of the word file `name` in every language, as its words."""
    return frozenset(
        tuple(line.split()) for language in LANGUAGES for line in word_lines(language, name)
    )


MONEY_WORDS: Final = phrases_of("money")
OWN_WORDS: Final = phrases_of("own_words")


def is_money_talk(text: str, tokens: list[Token] | None) -> bool:
    """A money word with nothing that can only mean the plan. `tokens` None: a word of the
    message is unknown, so only the own words are looked for."""
    words = WORD.findall(normalized(text))
    if not (_holds_any(words, MONEY_WORDS) or _asks_an_amount(tokens or [])):
        return False
    return not (_holds_any(words, OWN_WORDS) or _names_its_own(tokens or []))


def _asks_an_amount(tokens: list[Token]) -> bool:
    phrases = [meaning_of(token) for token in tokens if token.role == "plan_topic"]
    topics = {phrase.topic for phrase in phrases}
    if PlanTopic.PRICE in topics and topics & PAID_TOPICS:
        return True
    if not any(token.role == "how_much" for token in tokens):
        return False
    return any(
        phrase.topic is not PlanTopic.PRICE and phrase.detail not in COUNTING_CASES
        for phrase in phrases
    )


def _names_its_own(tokens: list[Token]) -> bool:
    for token in tokens:
        if token.role in OWN_ROLES:
            return True
        if token.role == "plan_topic" and meaning_of(token).names_the_plan:
            return True
    return False


def _holds_any(words: list[str], phrases: frozenset[tuple[str, ...]]) -> bool:
    return any(_holds(words, phrase) for phrase in phrases)


def _holds(words: list[str], phrase: tuple[str, ...]) -> bool:
    size = len(phrase)
    for start in range(len(words) - size + 1):
        said = words[start : start + size]
        if said[:-1] == list(phrase[:-1]) and _is_word_or_suffixed(said[-1], phrase[-1]):
            return True
    return False


def _is_word_or_suffixed(said: str, word: str) -> bool:
    return said == word or any(said == word + suffix for suffix in LATIN_SUFFIXES)
