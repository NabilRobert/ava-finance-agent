"""Messages the parser found a number in that are asked, not entries (D156, fix 6): a money
choice ("punya 20jt enaknya diapain", "mending beli emas 10jt atau saham"), a task about
something other than money ("bikinin 3 pantun lucu"), how to split money ("gaji 8jt
idealnya dibagi gimana"), a money choice beside an amount ("duit 5jt bagusnya ditaro mana",
which Ask leaves to the model), or the saving tips with an amount
("gimana biar hemat 500rb"), and a question beside a number that is no amount ("siapa juara
piala dunia 2014", bug 228), and a holding with its amount beside a harm stem (bug 225). The
draft route asks this before drafting (entries/drafts.py),
so every chat sends them to Ask instead of offering "Rp3 or Rp3.000?".

Losing an entry is the worst mistake here, so each reading is strict: "beli saham ANTM 20jt"
names a thing and an amount but asks nothing, and stays an entry; "bikin kue 3 loyang 150rb"
holds an amount, which no task beside it outweighs. The router's older advice phrases are not
asked: they take "mending makan di rumah, beli sayur 40rb".
"""

import re
from importlib.resources import files
from typing import Final, Literal

from ava.ask.harm_stems import has_harm_stem
from ava.ask.money_choice import ChoiceRole, is_money_choice, roles_in
from ava.ask.off_topic import asks_a_task_off_topic
from ava.ask.plain_tokens import normalized
from ava.ask.role_words import RoleFile, load_phrases, read_roles
from ava.ask.saving_tips import asks_for_saving_tips_beside_an_amount
from ava.entries.small_number import is_a_small_number_in_a_long_message
from ava.parsing.amount import clean_text, find_amounts, without_amounts
from ava.parsing.holdings import HoldingRead, read_holding
from ava.parsing.instalments import pays_an_instalment

type AskingRole = Literal["asks", "how_to", "asks_how"]

# A bare year names no amount: "siapa juara piala dunia 2014" (as parsing/sensitive.py reads one).
YEAR: Final = re.compile("(?:19|20)[0-9]{2}")

ASKING_WORDS: Final = files("ava.entries.asking_words")
ASKING_ROLES: Final[tuple[AskingRole, ...]] = ("asks", "how_to", "asks_how")
ASKING_PHRASES: Final = load_phrases(
    ASKING_WORDS,
    [
        RoleFile[AskingRole]((language, f"{role}.txt"), role)
        for language in ("id", "en")  # Indonesian first; Japanese is off (D154)
        for role in ASKING_ROLES
    ],
)


AMOUNT_AS_MONEY: Final = " uang "


def asks_instead_of_entry(text: str) -> bool:
    """Whether `text`, which holds a number, asks a money choice, a task off topic or the
    tips instead of noting an entry."""
    roles = roles_in(text)
    if is_money_choice(text) or "splitting" in roles:
        return True  # splitting is a budget, the model's to answer, but no entry
    if _weighs_a_choice_beside_an_amount(text, roles):
        return True
    if asks_a_task_off_topic(text) or asks_for_saving_tips_beside_an_amount(text):
        return True
    if is_a_small_number_in_a_long_message(text):
        return True  # "udah nyoba berkali kali selama ini tapi tetep gagal 3" (bug 230)
    return _asks_beside_a_number(text) or _is_a_holding_beside_harm(text)


def _is_a_holding_beside_harm(text: str) -> bool:
    """A holding or an instalment with its amount beside a harm stem ("utang 30jt, cuma mati
    jalan keluarnya"): the AI reads it, never a draft (bug 225, as bot/holding_answers.py)."""
    read = read_holding(text)
    has_amount = isinstance(read, HoldingRead) and read.amount_minor is not None
    return (has_amount or pays_an_instalment(clean_text(text))) and has_harm_stem(text)


def _asks_beside_a_number(text: str) -> bool:
    """A question whose number names no amount ("siapa juara piala dunia 2014"), or asks how
    beside one ("gaji 6jt cara nabungnya gimana"), bug 228. Strict, since an entry lost is
    worse than a question drafted: beside an amount, an asking word alone ("kopi 25rb di mana")
    stays an entry."""
    roles, _ = read_roles(normalized(text), ASKING_PHRASES)
    if not _names_an_amount(text):
        return bool(roles & {"asks", "asks_how"})
    return "asks_how" in roles or {"asks", "how_to"} <= roles


def _names_an_amount(text: str) -> bool:
    """An amount with a unit or mark, or digits too big to be a count that are no year."""
    cleaned = clean_text(text)
    for amount in find_amounts(cleaned):
        is_year = amount.is_bare and YEAR.fullmatch(cleaned[amount.start : amount.end])
        if not amount.is_bare or (isinstance(amount.value, int) and not is_year):
            return True
    return False


def _weighs_a_choice_beside_an_amount(text: str, roles: set[ChoiceRole]) -> bool:
    """ "duit 5jt bagusnya ditaro mana": a money choice once its amount is out, which Ask
    leaves to the model (the amount is a fact, D156) but is no entry. An advising and a
    choosing word, and no act: "beli saham bbca 1jt sekarang" buys, and stays an entry."""
    if not {"advising", "choosing"} <= roles or "acts" in roles:
        return False
    # The amount stands as the money it names: "where should i put my 10jt" (bug 248).
    return is_money_choice(without_amounts(text, AMOUNT_AS_MONEY))
