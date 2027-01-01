"""Where a holding word stands in a message (bugs 225, 226), for parsing/holdings.py.

A holding word alone doesn't make a message a holding. With no amount, the message must be
nothing but a holding: one clause, the holding word first (or after "punya", "aku punya")
and a short name after it ("deposito bca", "tanah warisan"). "Ayahku baru wafat, rumah jadi
sepi" names a house but is no holding, and it goes on to the entry route and Ask instead of
being told to write the amount. A gold or silver word inside a name ("kopi emas 20rb",
"bantal sofa warna emas 45rb") with a rupiah amount is an entry's name, never grams to ask
for: only first (or after "punya" or a trade word, "beli emas 2jt") does it name the holding.
A currency word stays a holding's: the entry route refuses foreign money anyway.
"""

import re
from collections.abc import Iterable
from itertools import chain
from typing import Final

from ava.metadata.vocabulary import HoldingKind
from ava.parsing.amount import Currency
from ava.parsing.holding_words import (
    BALANCE_WORDS,
    CURRENCY_WORDS,
    HAVE_WORDS,
    HOLDING_KINDS,
    LEADING_HAVE_WORDS,
    PLAIN_HOLDING_KINDS,
    TRADE_WORDS,
    YEN_WORDS,
)
from ava.parsing.money_numbers import amounts_that_could_be_money

# The words a holding's name may have after its holding word: "tanah di bogor", "rumah
# warisan ibu". A longer message is saying something else.
MAX_NAME_WORDS: Final = 3
# A mark that starts another clause: "ayahku baru wafat, rumah jadi sepi". A dot or comma
# inside a number ("10.000.000", "1,5jt") is none.
CLAUSE_MARK: Final = re.compile(r"[,;.!?](?:\s|$)|\n")
# What stands between two things in one message: "tabungan bca 5jt dan emas 10 gram".
BETWEEN_PARTS: Final = re.compile(
    rf"{CLAUSE_MARK.pattern}|\s(?:dan|sama|and|&|\+)\s", re.IGNORECASE
)
# Words that are part of an amount, not of the name: "10 gram", "2 jt", "$ 300".
AMOUNT_WORDS: Final = frozenset(
    {"gram", "gr", "g", "kg", "kilo", "グラム", "jt", "juta", "million", "rb", "ribu", "k", "m",
     "miliar", "$", "€", "¥"}
)  # fmt: skip
END_MARKS: Final = ".!"
WEIGHED_KINDS: Final = frozenset({HoldingKind.GOLD, HoldingKind.SILVER})


def holding_words(own_names: Iterable[str]) -> tuple[str, ...]:
    """Every word that can name a holding, the person's own kinds' names among them."""
    kind_words = chain.from_iterable(words for _, _, words in HOLDING_KINDS + PLAIN_HOLDING_KINDS)
    currency_words = chain.from_iterable(CURRENCY_WORDS.values())
    return (*kind_words, *currency_words, *YEN_WORDS, *BALANCE_WORDS, *own_names)


def metal_words() -> tuple[str, ...]:
    """The gold and silver words: a holding of them is counted in grams."""
    metals = (words for kind, _, words in HOLDING_KINDS if kind in WEIGHED_KINDS)
    return tuple(chain.from_iterable(metals))


def _after_lead(body: str, leads: Iterable[str]) -> str:
    for lead in sorted(leads, key=len, reverse=True):
        if body.startswith(f"{lead} "):
            return body[len(lead) + 1 :]
    return body


def is_amount_word(word: str) -> bool:
    lowered = word.lower()
    return bool(re.search(r"\d", word)) or lowered in AMOUNT_WORDS or lowered in HAVE_WORDS


def _without_leading_amount(rest: str) -> str:
    """`rest` from its first word that is no amount: "2 juta dolar" is "dolar"."""
    words = rest.split()
    while words and is_amount_word(words[0]):
        words = words[1:]
    return " ".join(words)


def _leading_word(rest: str, words: Iterable[str]) -> str | None:
    """The longest of `words` that `rest` starts with, as a whole word."""
    for word in sorted(words, key=len, reverse=True):
        if re.match(rf"{re.escape(word)}(?!\w)", rest):
            return word
    return None


def is_only_a_holding(body: str, words: Iterable[str]) -> bool:
    """Whether `body` is a holding's name and nothing else: one clause, a holding word first
    or after "punya" (an amount it couldn't read may stand there: "punya 2m dolar"), and at
    most MAX_NAME_WORDS words of name after it."""
    said = body.strip().rstrip(END_MARKS)
    if CLAUSE_MARK.search(said):
        return False
    rest = _without_leading_amount(_after_lead(said, LEADING_HAVE_WORDS))
    word = _leading_word(rest, words)
    if word is None:
        return False
    name = [part for part in rest[len(word) :].split() if not is_amount_word(part)]
    return len(name) <= MAX_NAME_WORDS


def is_inside_a_name(body: str, words: Iterable[str]) -> bool:
    """Whether a gold or silver word (`words`) stands inside an entry's name: not first,
    nor after "punya" or a trade word, beside a rupiah amount ("kopi emas 20rb")."""
    rest = _after_lead(body.strip(), (*LEADING_HAVE_WORDS, *TRADE_WORDS))
    if _leading_word(_without_leading_amount(rest), words) is not None:
        return False
    return any(
        not amount.is_bare and amount.currency is Currency.IDR
        for amount in amounts_that_could_be_money(body)
    )
