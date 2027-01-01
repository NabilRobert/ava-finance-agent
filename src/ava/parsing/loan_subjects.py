"""What a loan is for, in its own name or in a payment's ("cicilan motor", "utang ke Budi"), so
holdings/loan_match.py can tell which loan a payment lowers (D162).

Both names lose the words that only say "a loan", "this month" or "I": "Utang Motor" and
"cicilan motor ke 3 bulan ini" are both about {"motor"}. A name that says someone else pays
("Budi bayar utang", "dibayar utang") pays none of the person's loans.
"""

import re
from typing import Final

from ava.metadata.vocabulary import HoldingKind
from ava.parsing.dates import MONTHS
from ava.parsing.holding_words import HOLDING_KINDS, INSTALMENT_WORDS, STILL_OWED_WORDS
from ava.parsing.widths import fold_widths

LOAN_WORDS: Final = frozenset(INSTALMENT_WORDS).union(
    *(words for kind, _side, words in HOLDING_KINDS if kind == HoldingKind.LOAN)
)
# These say which loan too: "kpr" is never the motorbike's.
SAYS_WHICH_LOAN: Final = frozenset({"kpr", "paylater"})
# A KPR is a home's loan, so "cicilan rumah" pays the one named "KPR".
HOME_LOAN: Final = "kpr"
HOME: Final = "rumah"
PAY_WORDS: Final = frozenset(
    "bayar byr lunasi lunasin balikin kembaliin pay paid repay repaid".split()
)
# Money coming back to the person, lent out, or paid for someone else: not their own loan.
NOT_THEIR_OWN: Final = frozenset(
    "dibayar dibayarin bayarin terima diterima kasih ngasih pinjemin pinjamin minjemin minjamin"
    " received got lend lent".split()
)
# Costs beside the loan, and what is left of it: paying these leaves what is owed as it was.
NOT_A_REPAYMENT: Final = frozenset(
    "bunga denda biaya admin asuransi dp interest fee fees fine".split()
).union(STILL_OWED_WORDS)
# Who pays, when, and which instalment: nothing about what the loan is for.
# Written without "nya", which _words_of takes off: "akhirnya" is "akhir".
FILLERS: Final = frozenset(
    "aku saya gue gua gw i my udah sudah udh already barusan tadi kemarin just"
    " ini itu lagi the this for to of ke dari buat untuk di yang yg sama"
    " bulan bln bulanan month monthly minggu week tahun year x kali"
    " habis abis baru bru barusan akhir alhamdulillah finally"
    " hari malam malem pagi siang sore today yesterday morning afternoon evening night"
    " senin selasa rabu kamis jumat sabtu ahad"
    " monday tuesday wednesday thursday friday saturday sunday".split()
)
# Months that are people's names too: "utang april" may be owed to April.
MONTHS_AND_NAMES: Final = frozenset("april mei may juni june juli".split())
# Beside one of these, such a name is the month: "cicilan april", "utang bulan april".
SAYS_A_MONTH: Final = frozenset(INSTALMENT_WORDS).union("bulan bln month".split())
# Two words that name one thing: a hospital's bill is about no house.
HOSPITAL: Final = "rumah sakit"
# The hospital, a word, or the number of an instalment ("3", "1/12").
_WORD: Final = re.compile(rf"\b{HOSPITAL}\b|[^\W\d_][\w']*|\d+")


def _words_of(name: str) -> list[str]:
    """Its words, without the ending that says "the" or "my" ("motornya")."""
    return [word.removesuffix("nya") for word in _WORD.findall(fold_widths(name).lower())]


def _subject(words: list[str]) -> frozenset[str]:
    """With no other word to say what the loan is for, "utang april" is owed to April."""
    only_months = MONTHS.keys() - MONTHS_AND_NAMES
    no_subject = (LOAN_WORDS - SAYS_WHICH_LOAN) | PAY_WORDS | FILLERS | only_months
    named = {word for word in words if word not in no_subject and not word.isdigit()}
    if HOME_LOAN in named:
        named.add(HOME)
    without_months = named - MONTHS_AND_NAMES
    is_a_month = bool(without_months) or not SAYS_A_MONTH.isdisjoint(words)
    return frozenset(without_months if is_a_month else named)


def _someone_else_pays(words: list[str]) -> bool:
    """Whether a name stands before the pay word: "budi bayar utang", not "aku bayar utang"
    or "motor cicilan bayar"."""
    if not NOT_THEIR_OWN.isdisjoint(words):
        return True
    pay_places = [place for place, word in enumerate(words) if word in PAY_WORDS]
    before = words[: pay_places[0]] if pay_places else []
    return LOAN_WORDS.isdisjoint(before) and bool(_subject(before))


def says_it_pays(message: str) -> bool:
    """Whether a message says money was paid: "bayar utang budi 500rb" or "cicilan motor 1jt".
    "utang budi 500rb" doesn't: it is a new debt. Only the message can tell, as an entry's name
    drops "bayar"."""
    return not (PAY_WORDS | frozenset(INSTALMENT_WORDS)).isdisjoint(_words_of(message))


def loan_subject(name: str) -> frozenset[str]:
    """What the loan is for; empty when its name says only that it is a loan ("Utang")."""
    return _subject(_words_of(name))


def paid_subject(name: str) -> frozenset[str] | None:
    """What a spending entry's name says is being paid off: empty when it doesn't say which
    loan ("cicilan bulan ini"), None when it pays none of the person's."""
    words = _words_of(name)
    is_a_repayment = not LOAN_WORDS.isdisjoint(words) and NOT_A_REPAYMENT.isdisjoint(words)
    if not is_a_repayment or _someone_else_pays(words):
        return None
    return _subject(words)
