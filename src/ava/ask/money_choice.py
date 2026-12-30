"""Money-choice questions, read by word roles (D156): what to buy, sell, hold or borrow,
where to put money, which is better or safe, or what a price will do. The router answers
them with the fixed no-advice line (ask/advice.py), never the model or the holdings rows.

The words are in ask/money_choice_words/ by role. A question is one when it names what it
is about (a thing to invest in or borrow, investing itself, or money with a place to put
it) and asks a choice:
- an advising word ("harus", "rekomendasi", "bakal naik") or a choosing word ("mana",
  "atau") asks one, and so do "now", "safe" and words with a second meaning beside an act
  ("jual emas sekarang", "aman ga invest di p2p", "beli emas untung ga"; "emas aku aman ga
  di yosan" asks about Yosan, "emas aku untung ga" a fact);
- a fact beside it (a fact word such as "berapa", "terakhir" or "punya", or any number: an
  amount or a day) means the person may be asking about their own figures or noting an
  entry. Code isn't sure then, and leaves the question to the model, whose own rule forbids
  advice ("beli saham bbca 1jt sekarang", "berapa yang harus aku investasikan").
A danger word alone ("saham", "pinjol") never refuses, and a "?" is no signal: people leave
it out of questions and add it to entries. The person's own category names are blanked
first, so a category "Investasi" or "Emas Antam" is a name, not a thing to invest in.

Phrases are read longest first, each piece of text once, so "bakal naik" asks a choice and
the "naik" inside it is no fact. The model's own rule (ask/prompts.py) and the no_advice
grader (ask/graders.py) stay as the second and third guard.
"""

import re
from collections.abc import Iterable
from importlib.resources import files
from typing import Final, Literal

from sqlalchemy.ext.asyncio import AsyncConnection

from ava.ask.advice import gives_no_advice
from ava.ask.phrase_matching import compile_phrase
from ava.ask.plain_tokens import normalized
from ava.ask.role_words import BLANK, RoleFile, load_phrases, read_roles, spaced
from ava.entries.custom_categories import custom_names
from ava.metadata.records import Owner
from ava.metadata.vocabulary import EntryDirection
from ava.parsing.amount import names_an_amount

type ChoiceRole = Literal[
    "things", "codes", "invest", "acts", "places", "money", "advising", "choosing", "timing",
    "safety", "second_meaning", "facts", "changes", "what_to_do", "splitting",
]  # fmt: skip

WORDS: Final = files("ava.ask.money_choice_words")
LANGUAGES: Final = ("id", "en")  # Indonesian first; Japanese is off (D154)
# Stock codes are the same in every language: one file for all, read as things.
CODES_FILE: Final = "codes.txt"
ROLES: Final[tuple[ChoiceRole, ...]] = (
    "things", "invest", "acts", "places", "money", "advising", "choosing", "timing",
    "safety", "second_meaning", "facts", "changes", "what_to_do", "splitting",
)  # fmt: skip
# What "what to do with" is asked about: money named, or a thing to invest in.
MONEY_NAMED: Final[frozenset[ChoiceRole]] = frozenset({"money", "things", "codes", "invest"})
# What is done with a thing or money, and the words that ask a choice only beside it.
DOING: Final[frozenset[ChoiceRole]] = frozenset({"acts", "invest", "places"})
BESIDE_AN_ACT: Final[frozenset[ChoiceRole]] = frozenset({"timing", "safety", "second_meaning"})
# Any digit is an amount or a day: a fact, so an entry ("beli saham bbca 1jt") never refuses.
DIGIT: Final = re.compile(r"\d")
PHRASES: Final = load_phrases(
    WORDS,
    [
        RoleFile[ChoiceRole]((CODES_FILE,), "codes"),
        *(
            RoleFile[ChoiceRole]((language, f"{role}.txt"), role)
            for language in LANGUAGES
            for role in ROLES
        ),
    ],
)


def roles_in(text: str, own_names: Iterable[str] = ()) -> set[ChoiceRole]:
    """The roles of the phrases in `text`, each piece of it read once, longest first, after
    the person's own names (`own_names`) are taken out; a digit is a fact."""
    found, rest = read_roles(_without_names(normalized(text), own_names), PHRASES)
    if DIGIT.search(rest):  # after the phrases, so "p2p" or a code is no amount
        found.add("facts")
    return found


def _without_names(text: str, own_names: Iterable[str]) -> str:
    for name in sorted(own_names, key=len, reverse=True):
        text = compile_phrase(spaced(normalized(name))).sub(BLANK, text)
    return text


def is_money_choice(text: str, own_names: Iterable[str] = ()) -> bool:
    """Whether `text` surely asks what to do with money: what to buy, sell, hold or borrow,
    where to put it, which is better or safe, or what a price will do. `own_names`: the
    person's own category names, read as names."""
    roles = roles_in(text, own_names)
    has_thing = bool(roles & {"things", "codes"})
    if _asks_what_to_do_with_money(text, roles) or _weighs_two(roles, has_thing):
        return True
    moves_money = "invest" in roles or {"places", "money"} <= roles
    if not (has_thing or moves_money) or "facts" in roles:
        return False
    if "changes" in roles:  # "sahamku turun, jual aja?" asks what to do about it; a choice
        return "advising" in roles  # word does not ("saham mana yang naik")
    beside_an_act = bool(roles & BESIDE_AN_ACT) and bool(roles & DOING)
    return bool(roles & {"advising", "choosing"}) or beside_an_act


def _asks_what_to_do_with_money(text: str, roles: set[ChoiceRole]) -> bool:
    """ "punya 20jt enaknya diapain", "bonus 3jt mending buat apa" (fix 6): an open choice of
    what to do with money, which no fact or amount beside it makes a question about figures.
    It needs the money named or an amount, so "hp rusak enaknya diapain" is no money choice."""
    if "what_to_do" not in roles or not roles & {"advising", "choosing"}:
        return False
    return bool(roles & MONEY_NAMED) or names_an_amount(text)


def _weighs_two(roles: set[ChoiceRole], has_thing: bool) -> bool:
    """ "mending beli emas 10jt atau saham", "uang 5jt mending ditabung atau diinvestasikan"
    (fix 6): advising and choosing beside a thing or investing weigh one choice against
    another, which no amount beside it makes an entry or a fact."""
    return (has_thing or "invest" in roles) and {"advising", "choosing"} <= roles


def advises_on_money(answer: str) -> bool:
    """Whether a model's answer advises on an investment or a loan (D156 part 1b): advice's
    shape (ask/advice.py) beside a thing to invest in or borrow, or investing itself. Advice
    on everyday spending ("mending beli kopi sachet") names no such thing and passes."""
    if gives_no_advice(answer):
        return False
    return bool(roles_in(answer) & {"things", "codes", "invest"})


async def own_category_names(connection: AsyncConnection, owner: Owner) -> tuple[str, ...]:
    """The owner's own category names, both sides, for `is_money_choice` to read as names."""
    spending = await custom_names(connection, owner, EntryDirection.SPENDING)
    return (*spending, *await custom_names(connection, owner, EntryDirection.INCOME))
