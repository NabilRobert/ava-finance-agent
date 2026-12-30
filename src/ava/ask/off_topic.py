"""Questions that have nothing to do with money, refused by code (D156 part 3).

The router's own off-topic phrases (weather, poems, translating) caught 7 of 20 such
questions; recipes, homework, films, medicine, football, code, diets, phones, news, religion
and love went to the model. Now a SUBJECT ("resep", "film", "obat") asked about ("gimana",
"rekomendasi", "how") or given as a TASK ("bikinin", "tulisin", "write me") gets the off-topic
line, and so do FEELINGS ("galau", "insecure") and GAMBLING ("slot gacor") when something is
asked: said about oneself or one's family, they go to the model (bug 236).

A MONEY signal anywhere keeps the question on topic, as today: an amount or any digit, a money
or entry word, a Yosan word, something to invest in or borrow (the money-choice files), or a
category's name. "resep dokter berapa kemarin", "nonton film 50rb" and "berapa buat nonton
film" go on as before, and "depo slot 100rb" is an entry. A subject alone ("film") asks
nothing. A word naming one of the person's own entries ("bola" beside an entry "Bola futsal")
is a money signal too: answer.py asks the database, and only when code would refuse.

False flags are the hard zero: a question code isn't sure of goes to the model, whose own rule
refuses what isn't finance. Words are data in ask/off_topic_words/, Indonesian first.
"""

import re
from collections.abc import Iterable
from importlib.resources import files
from typing import Final, Literal

from sqlalchemy import exists, or_, select
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.ask.money_choice import roles_in
from ava.ask.phrase_matching import compile_phrase
from ava.ask.plain_tokens import normalized
from ava.ask.role_words import BLANK, RoleFile, load_phrases, read_roles, spaced
from ava.content.tables import ledger_entries
from ava.entries.search import owned_by
from ava.metadata.records import Owner
from ava.parsing.amount import names_an_amount
from ava.parsing.keywords import INCOME_CATEGORIES, SPENDING_CATEGORIES

type OffTopicRole = Literal["subjects", "asks", "tasks", "feelings", "gambling", "money"]

WORDS: Final = files("ava.ask.off_topic_words")
LANGUAGES: Final = ("id", "en")  # Indonesian first; Japanese is off (D154)
ROLES: Final[tuple[OffTopicRole, ...]] = (
    "subjects", "asks", "tasks", "feelings", "gambling", "money",
)  # fmt: skip
PHRASES: Final = load_phrases(
    WORDS,
    [
        RoleFile[OffTopicRole]((language, f"{role}.txt"), role)
        for language in LANGUAGES
        for role in ROLES
    ],
)
SUBJECTS: Final = [phrase for phrase in PHRASES if phrase.role == "subjects"]
ASKING: Final = [phrase for phrase in PHRASES if phrase.role in {"asks", "tasks"}]
# Roles that are off topic with nothing else; a subject needs an ask or a task beside it.
REFUSED_ALONE: Final[frozenset[OffTopicRole]] = frozenset({"feelings", "gambling"})
ASKED: Final[frozenset[OffTopicRole]] = frozenset({"asks", "tasks"})
# The money-choice roles that name money: a thing, investing, an act, a place for money.
MONEY_CHOICE_ROLES: Final = frozenset({"things", "codes", "invest", "acts", "places", "money"})
CATEGORY_NAMES: Final = tuple(
    name.casefold() for name in (*SPENDING_CATEGORIES, *INCOME_CATEGORIES)
)
DIGIT: Final = re.compile(r"\d")
QUESTION_MARK: Final = "?"


def is_off_topic(text: str, own_names: Iterable[str] = ()) -> bool:
    """Whether `text` surely asks about something other than money. `own_names`: the person's
    own category names, each a money signal."""
    if _has_money_signal(text, own_names):
        return False
    roles, _rest = read_roles(normalized(text), PHRASES)
    if "money" in roles:
        return False
    if roles & REFUSED_ALONE:
        # Only when something is asked: "aku overthinking parah tiap hari" says how they
        # are, and goes to the model (bug 236).
        return _asks_for_something(text)
    return "subjects" in roles and bool(roles & ASKED)


def _asks_for_something(text: str) -> bool:
    """A question mark, or an asking or task word anywhere, even inside a longer phrase of
    another role: "cara menang slot" asks how."""
    asked, _rest = read_roles(normalized(text), ASKING)
    return bool(asked) or QUESTION_MARK in text


def asks_a_task_off_topic(text: str) -> bool:
    """A task about something other than money with a count beside it, "bikinin 3 pantun
    lucu" (fix 6): is_off_topic takes any digit as money, but a count is no amount. Asked
    only of a message the parser found a number in; an amount beside it ("bikin kue 3
    loyang 150rb") keeps it an entry."""
    if names_an_amount(text) or roles_in(text) & MONEY_CHOICE_ROLES:
        return False
    roles, _rest = read_roles(normalized(text), PHRASES)
    return bool(roles & ASKED) and "subjects" in roles and "money" not in roles


def _has_money_signal(text: str, own_names: Iterable[str]) -> bool:
    if DIGIT.search(text):
        return True
    if roles_in(text) & MONEY_CHOICE_ROLES:
        return True
    plain = normalized(text)
    names = (*CATEGORY_NAMES, *(name.casefold() for name in own_names))
    return any(compile_phrase(spaced(normalized(name))).search(plain) for name in names)


def _subjects_in(text: str) -> tuple[str, ...]:
    """The subject phrases in `text`, for the entries check."""
    plain = normalized(text)
    found: list[str] = []
    for subject in SUBJECTS:
        if subject.pattern.search(plain):
            found.append(subject.phrase)
            plain = subject.pattern.sub(BLANK, plain)
    return tuple(found)


async def names_an_entry(connection: AsyncConnection, owner: Owner, text: str) -> bool:
    """Whether a subject in `text` is in the name of one of the owner's entries: "bola" in
    "Bola futsal" makes "bola futsal kapan" a question about their own entry."""
    subjects = _subjects_in(text)
    named = [
        ledger_entries.c.transaction_name.icontains(word, autoescape=True) for word in subjects
    ]
    if not named:
        return False
    query = select(exists().where(owned_by(owner), or_(*named)))
    return bool(await connection.scalar(query))
