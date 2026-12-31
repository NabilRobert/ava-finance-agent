"""Money someone gave the person is money in, whatever it is meant for: "dikasih tante 400rb",
"dikasih tante, buat beli sepatu 400rb", "dapat uang dari mama buat bayar kos 1jt".

Sure only when the words say who gave it. "adik dikasih 50rb" and "dikasih ke adik 50rb" are
money given away, "dikasih tante sepatu 400rb" is a thing, and "beli sepatu 400rb, dikasih
tante uangnya" is a purchase that happened: none of them is read here, so each stays as the
other rules read it (message.py: _read_direction).
"""

import re
from typing import Final

from ava.parsing.holding_place import CLAUSE_MARK
from ava.parsing.keywords import SPENDING_VERBS
from ava.parsing.starter_words import starter_category

# People who give money, as they are called. "-ku" and "-nya" may follow: "mamaku", "bosnya".
_GIVERS: Final = (
    "tante|om|oom|paman|bibi|bude|budhe|pakde|pakdhe|bulik|paklik|tulang|mama|mamah|mamak|mami|"
    "emak|bunda|umi|nyokap|papa|papah|papi|ayah|abi|bokap|ortu|orang ?tua|nenek|kakek|eyang|"
    "oma|opa|mbah|kakak|abang|sepupu|suami|pacar|mertua|ipar|saudara|sodara|keluarga|temen|"
    "teman|sahabat|bos|boss|atasan|majikan|tetangga"
)
# Strangers are called so too: "dikasih ibu pengemis 5rb" is money given away. Only alone.
_PARENTS_OR_STRANGERS: Final = "ibu|bapak"
# People one gives to more often, with the "ke" left out: "dikasih adik 50rb". Givers only
# after a "dari" or before a "gave me".
_YOUNGER: Final = "adik|adek|anak|keponakan|ponakan|istri"
_ENGLISH_GIVERS: Final = (
    "aunt|auntie|uncle|mom|mum|mother|dad|father|parents|grandma|grandpa|brother|sister|"
    "friend|boss|husband|wife|son|daughter"
)
_PURPOSE_WORDS: Final = "buat|untuk|utk|bwt|to|for"
_MONEY_WORDS: Final = "uang|duit|transferan|kiriman|money"
_MONEY: Final = rf"(?:(?:{_MONEY_WORDS}) )?"
_ALONE: Final = rf"(?=\W*$| ?[,;.]| (?:{_PURPOSE_WORDS}|{_MONEY_WORDS}|tadi|barusan)\b)"
_GIVER: Final = (
    rf"(?:(?:{_GIVERS})(?:ku|nya)?\b|(?:{_PARENTS_OR_STRANGERS})(?:ku\b|nya\b|{_ALONE}))"
)
_ANYONE: Final = rf"(?:{_GIVER}|(?:{_YOUNGER})(?:ku|nya)?\b|(?:my )?(?:{_ENGLISH_GIVERS})\b)"
_WAS_GIVEN: Final = "(?:dikasih|dikasi|diberi|dikirimin|dikirimi|ditransfer|ditransferin)"
# "dikasih tante", "dikasih uang sama om"; "aku dikasih"; "dapat dari tante"; "aunt gave me".
_GIVEN: Final = re.compile(
    rf"\b{_WAS_GIVEN} {_MONEY}(?:(?:sama|ama) )?{_GIVER}"
    rf"|\b{_WAS_GIVEN} {_MONEY}(?:dari|oleh) {_ANYONE}"
    rf"|\b(?:aku|saya|gue|gua|gw) {_WAS_GIVEN}(?:{_ALONE}|(?= (?:sama|ama|dari|oleh)\b)| {_ANYONE})"
    rf"|\b(?:dapat|dapet|terima|nerima|got|received) {_MONEY}(?:dari|from) {_ANYONE}"
    rf"|\b{_ANYONE} gave me\b"
)
# All that may stand before it. Anyone or anything else there may be who was given the money
# ("adik dikasih mama 50rb") or what was paid ("uang kos ditransfer papa 1jt").
_BEFORE_IT: Final = frozenset(
    "aku saya gue gua gw w i abis habis baru barusan tadi hari ini alhamdulillah".split()
)
_PURPOSE: Final = re.compile(rf"\b(?:{_PURPOSE_WORDS})\b")
_MONEY_FIRST: Final = re.compile(rf"(?:{_MONEY_WORDS})\b")
# Given to someone else, money to give back, or a bill: no income, whoever it came from.
_NOT_THEIRS: Final = re.compile(
    r"\b(?:ke|kepada|pinjaman|utang|hutang|kredit|titipan|loan|bon|nota|struk)\b"
)
_WORD: Final = re.compile("[a-z]+")


def is_given_money(description: str) -> bool:
    """Whether the message, less its amounts, says someone gave the person money."""
    given = _GIVEN.search(description)
    if given is None or _NOT_THEIRS.search(description):
        return False
    if not _BEFORE_IT.issuperset(_WORD.findall(description[: given.start()])):
        return False
    return not any(
        _names_a_purchase(part) for part in CLAUSE_MARK.split(description[given.end() :])
    )


def _names_a_purchase(clause: str) -> bool:
    """Something bought or given in the clause, before any word saying what money is for:
    "sepatu", "beli sepatu", but not "buat beli sepatu" nor "uang jajan"."""
    said = _PURPOSE.split(clause)[0].strip()
    if _MONEY_FIRST.match(said):
        return False
    return not SPENDING_VERBS.isdisjoint(_WORD.findall(said)) or starter_category(said) is not None
