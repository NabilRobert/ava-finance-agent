"""Reading a message as a holding (D55, AS7): rules only, no model, so the name never leaves
the server. Only for people with assets switched on; everyone else's messages never reach it.

A message is a holding when it starts with "aset", or has a holding word (src/ava/parsing/
holding_words.py): a kind ("emas", "hutang", "tanah"), a foreign currency ("dolar") or
"punya" (I have). Money going out for one ("bensin motor", "cicilan motor 1,2jt") stays an
entry; parsing/instalments.py tells a payment from what is still owed.
Buying or selling one ("beli emas 2jt") could be either, so the person picks (ASK_KIND).

What it reads: the kind, any foreign currency, the name the card shows, and the amount
(src/ava/parsing/holding_amounts.py: grams for gold, cents for dollars, a typed value
for anything else).
A missing amount or kind is left None: the draft asks for it (amount) or the person picks
it from buttons (kind).

A person's own kinds (D61) are holding words too: "saham bbca 10jt" is a holding of their
"Saham". The longest word still wins, and a custom name as long as a fixed word beats it
("deposito" is their own "Deposito", not savings): they made it to be picked. A custom kind
is valued by hand, so it is stored as `other` (src/ava/holdings/kind_choice.py). An own kind
named like a spending word ("Kopi") counts only after "aset", so coffee stays spending.
"""

import re
from dataclasses import dataclass
from typing import Final, Literal

from ava.metadata.vocabulary import HoldingKind, HoldingSide
from ava.parsing.amount import clean_text
from ava.parsing.holding_amounts import read_amount
from ava.parsing.holding_place import (
    BETWEEN_PARTS,
    WEIGHED_KINDS,
    holding_words,
    is_amount_word,
    is_inside_a_name,
    is_only_a_holding,
    metal_words,
)
from ava.parsing.holding_words import (
    ALWAYS_A_HOLDING,
    BALANCE_WORDS,
    CURRENCY_WORDS,
    HAVE_WORDS,
    HOLDING_KINDS,
    MONEY_MOVED_WORDS,
    PLAIN_HOLDING_KINDS,
    QUESTION_WORDS,
    SPENDING_WORDS,
    TRADE_WORDS,
    VALUE_BEFORE_AN_AMOUNT,
    VALUE_WORDS,
    YEN_WORDS,
)
from ava.parsing.instalments import pays_an_instalment
from ava.parsing.money_numbers import SERIES_PLACE, amounts_that_could_be_money, word_next_to
from ava.parsing.name_matching import fold_name
from ava.parsing.starter_words import starter_category
from ava.parsing.widths import fold_widths

ASK_KIND: Literal["ask_kind"] = "ask_kind"
MAX_NAME_CHARS = 200  # the holdings.name column
# What a loan is often for: "cicilan motor 500rb, mobil 1jt" pays two, and no car is owned.
PAID_OFF_KINDS: Final = frozenset({HoldingKind.VEHICLE, HoldingKind.PROPERTY})
_GLUED_AMOUNT = re.compile(r"\d[\d.,]*[a-z]*$", re.IGNORECASE)  # "5jt" at a word's end


@dataclass(frozen=True)
class HoldingRead:
    side: HoldingSide
    kind: HoldingKind | None  # None: the person picks it from buttons
    unit: str
    amount_minor: int | None  # None: the draft asks for it
    name: str
    custom_kind: str | None = None  # the person's own kind found, as they named it


# A person's own kind as the reader needs it: its name and its side.
type OwnKinds = tuple[tuple[str, HoldingSide], ...]
CUSTOM_BEATS_FIXED = 1  # a custom name wins a tie of length against any fixed word


@dataclass(frozen=True)
class KindFound:
    kind: HoldingKind
    side: HoldingSide
    custom_kind: str | None = None


def _is_japanese(word: str) -> bool:
    return any(ord(character) > 0x3000 for character in word)  # no spaces between words


def _word_pattern(word: str) -> str:
    # A mark ($, €) is written right before its digits: only a word needs an end boundary.
    after = "" if not word[-1].isalnum() else r"(?!\w)"
    return rf"(?<![\w$]){re.escape(word)}{after}"


def _has(cleaned: str, word: str) -> bool:
    if _is_japanese(word):
        return word in cleaned
    return re.search(_word_pattern(word), cleaned) is not None


def _without_name(cleaned: str, found: KindFound | None) -> str:
    """The text less the person's kind name found in it, so digits in the name ("Kopi
    35rb") are never read as the amount."""
    if found is None or found.custom_kind is None:
        return cleaned
    word = clean_text(found.custom_kind)
    if _is_japanese(word):
        return cleaned.replace(word, " ", 1)
    return re.sub(_word_pattern(word), " ", cleaned, count=1)


def _has_any(cleaned: str, words: tuple[str, ...]) -> bool:
    return any(_has(cleaned, word) for word in words)


def _has_name(cleaned: str, name: str) -> bool:
    """A person's kind name in the text, cleaned as the message was: lower-cased, not
    case-folded ("ß" stays "ß"), and without invisible characters, which may leave nothing."""
    word = clean_text(name)
    return bool(word) and _has(cleaned, word)


def _kind_of(cleaned: str, own_kinds: OwnKinds, is_plainly_a_holding: bool) -> KindFound | None:
    """The kind of the longest holding word in the text, the person's own kinds' names
    among them, and PLAIN_HOLDING_KINDS' words when the message is plainly a holding; a
    custom name, then the list's order, breaks a tie."""
    kinds = HOLDING_KINDS + (PLAIN_HOLDING_KINDS if is_plainly_a_holding else ())
    found: list[tuple[int, int, KindFound]] = [
        (len(word), -order, KindFound(kind, side))
        for order, (kind, side, words) in enumerate(kinds)
        for word in words
        if _has(cleaned, word)
    ]
    found += [
        (len(name), CUSTOM_BEATS_FIXED, KindFound(HoldingKind.OTHER, side, name))
        for name, side in own_kinds
        if _has_name(cleaned, name)
    ]
    if found:
        return max(found, key=lambda each: (each[0], each[1]))[2]
    is_balance = _has_any(cleaned, BALANCE_WORDS)
    return KindFound(HoldingKind.SAVINGS, HoldingSide.OWNED) if is_balance else None


def _currency_of(cleaned: str, is_plainly_a_holding: bool) -> str | None:
    """The foreign currency a message names, longest word first ("dolar singapura")."""
    named = [(word, unit) for unit, words in CURRENCY_WORDS.items() for word in words]
    if is_plainly_a_holding:
        named += [(word, "JPY") for word in YEN_WORDS]
    for word, unit in sorted(named, key=lambda pair: len(pair[0]), reverse=True):
        if _has(cleaned, word):
            return unit
    return None


def _name_part(word: str) -> str:
    """The word as the card shows it, or "" for an amount. Japanese is written without
    spaces, so an amount glued to its end ("貯金5jt") is cut off and digits inside a
    Japanese name ("24金") are kept."""
    if not _is_japanese(word):
        return "" if is_amount_word(word) else word
    return _GLUED_AMOUNT.sub("", word)


def _name(text: str) -> str:
    """The message as written, less a leading "aset" and the amount: what the card shows."""
    words = text.strip().split()
    if words and words[0].lower() in ALWAYS_A_HOLDING:
        words = words[1:]
    kept = [part for part in map(_name_part, words) if part]
    return (" ".join(kept) or text.strip())[:MAX_NAME_CHARS]


# Everyday spending words: an own kind named like one ("Kopi") isn't a holding word, or
# "kopi 25rb" would make coffee an asset (K9b). "aset kopi 25jt" still is one. These are the
# entry reader's words from before D123, kept here as a list of their own. It must not grow
# with the category lists (starter_words.py): those name ~3,000 things people also own as
# assets ("jam tangan", "sepeda", "lego", "時計"), and each one added would stop someone's own
# kind of that name being read (bug 153).
SPENDING_ITEM_WORDS: Final = frozenset(
    """
    makan makanan sarapan minum kopi ngopi nasi bakso soto sate mie ayam roti teh jajan
    gorengan kerupuk permen warteg warung gofood grabfood shopeefood
    grab gojek ojol ojek taksi bensin pertamax pertalite parkir tol krl mrt lrt busway
    transjakarta kereta angkot bus pesawat motor mobil
    belanja belanjaan indomaret alfamart shopee tokopedia lazada pasar supermarket baju
    sepatu tas laptop beras sabun sayur
    tagihan listrik pln pdam wifi internet indihome pulsa kuota kos kost sewa kontrakan
    cicilan bpjs asuransi pajak
    hiburan nonton bioskop netflix spotify youtube karaoke konser game liburan wisata
    obat dokter apotek klinik rs sakit gigi vitamin periksa
    """.split()
)


def _not_spending(own_kinds: OwnKinds) -> OwnKinds:
    return tuple(
        (name, side) for name, side in own_kinds if fold_name(name) not in SPENDING_ITEM_WORDS
    )


def _states_a_value(body: str) -> bool:
    """ "celengan kaleng isinya 200rb": a value or balance beside an amount, with no money
    moved, nothing asked ("net worth aku per 31 oktober berapa") and nothing bought named
    ("nasi box isinya 35rb" is food)."""
    if _has_any(body, (*TRADE_WORDS, *MONEY_MOVED_WORDS, *QUESTION_WORDS)):
        return False
    if starter_category(body) is not None:
        return False  # a listed thing is bought, Lainnya too: "hampers isinya 200rb"
    money = amounts_that_could_be_money(body)
    if not money:
        return False
    words_before = {word_next_to(amount, body)[0] for amount in money}
    return _has_any(body, VALUE_WORDS) or not words_before.isdisjoint(VALUE_BEFORE_AN_AMOUNT)


def _is_a_payment(body: str, found: KindFound | None) -> bool:
    """ "cicilan motor 1,2jt" is a payment (D162), and so is one of a series, "cicilan kulkas ke
    3 dari 12" (bug 247). Savings for one ("tabungan buat cicilan rumah 5jt"), a person's own
    kind named after one ("Dana Cicilan") and "punya cicilan motor 15jt" are still holdings."""
    if SERIES_PLACE.search(body) is not None:
        return True
    is_savings = found is not None and found.kind is HoldingKind.SAVINGS
    if is_savings or _has_any(body, HAVE_WORDS):
        return False
    return pays_an_instalment(_without_name(body, found))


def _has_a_holding_beside(text: str, home: str, own_kinds: OwnKinds) -> bool:
    """Whether a payment's message names a holding with its amount too: "cicilan motor 1,2jt,
    emas 10 gram". It is then read as a holding, for several_holdings.py to split."""
    parts = BETWEEN_PARTS.split(text)
    reads = [read_holding(part, home, own_kinds) for part in parts] if len(parts) > 1 else []
    return any(
        isinstance(read, HoldingRead)
        and read.amount_minor is not None
        and read.kind not in PAID_OFF_KINDS
        for read in reads
    )


def read_holding(
    text: str, home: str = "IDR", own_kinds: OwnKinds = ()
) -> HoldingRead | Literal["ask_kind"] | None:
    """The holding a message describes, ASK_KIND when it could be spending too, or None.
    `own_kinds` are the person's own kinds (D61), read as holding words."""
    cleaned = fold_widths(clean_text(text))
    words = cleaned.split()
    is_plain = bool(words) and words[0] in ALWAYS_A_HOLDING
    body = " ".join(words[1:]) if is_plain else cleaned
    is_question = "?" in body or (bool(words) and words[0] in QUESTION_WORDS)
    has_have = _has_any(body, HAVE_WORDS)
    kinds_read = own_kinds if is_plain else _not_spending(own_kinds)
    found = _kind_of(body, kinds_read, is_plain or has_have)
    is_an_entry = _has_any(body, SPENDING_WORDS) or (
        _is_a_payment(body, found) and not _has_a_holding_beside(text, home, own_kinds)
    )
    if not is_plain and (is_question or is_an_entry):
        return None
    currency = _currency_of(body, is_plain or has_have)
    if not (is_plain or has_have or found or currency):
        return ASK_KIND if _states_a_value(body) else None
    is_weighed = found is not None and found.kind in WEIGHED_KINDS
    if not is_plain and is_weighed and is_inside_a_name(body, metal_words()):
        return None  # "kopi emas 20rb" is coffee (bug 226)
    if not is_plain and _has_any(body, TRADE_WORDS):
        return ASK_KIND
    kind = found.kind if found else None
    if kind is None and currency is not None:
        kind = HoldingKind.FOREIGN_CURRENCY
    unit, amount = read_amount(_without_name(body, found), kind, currency, home)
    names = holding_words(name for name, _ in kinds_read)
    if amount is None and not is_plain and not is_only_a_holding(body, names):
        return None  # "ayahku baru wafat, rumah jadi sepi" is no holding (bug 225)
    side = found.side if found else HoldingSide.OWNED
    custom_kind = found.custom_kind if found else None
    return HoldingRead(side, kind, unit, amount, _name(text), custom_kind)
