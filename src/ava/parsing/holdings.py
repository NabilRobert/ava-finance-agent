"""Reading a message as a holding (D55, AS7): rules only, no model, so the name never leaves
the server. Only for people with assets switched on; everyone else's messages never reach it.

A message is a holding when it starts with "aset", or has a holding word (src/ava/parsing/
holding_words.py): a kind ("emas", "hutang", "tanah"), a foreign currency ("dolar") or
"punya" (I have). Money going out for one ("bensin motor", "bayar cicilan") stays an entry.
Buying or selling one ("beli emas 2jt") could be either, so the person picks (ASK_KIND).

What it reads:
- gold and silver: grams ("10 gram", "2g", "1 kg"), as milligrams; nothing else will do;
- a foreign currency: its amount with cents ("120,50 dolar" is 12050), and its juta or
  ribu ("2 juta dolar");
- anything else: a typed value, read as entries are ("300jt"), in its marked currency or
  the person's home one. "1,5m" is 1.5 miliar for property, where nobody means juta.
  A number with a unit or mark beats a bare one: "mobil 2019 150jt" is worth 150jt, and
  an area ("300 m2") is never money. A holding may pass an entry's Rp1 miliar, up to its
  column's limit: "rumah 1,5 miliar".
A missing amount or kind is left None: the draft asks for it (amount) or the person picks
it from buttons (kind).

A person's own kinds (D61) are holding words too: "saham bbca 10jt" is a holding of their
"Saham". The longest word still wins, and a custom name as long as a fixed word beats it
("deposito" is their own "Deposito", not savings): they made it to be picked. A custom kind
is valued by hand, so it is stored as `other` (src/ava/holding_kind_choice.py). An own kind
named like a spending word ("Kopi") counts only after "aset", so coffee stays spending.
"""

import re
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from typing import Literal

from ava.asset_units import CURRENCY_DIGITS, METAL_OF_KIND, MILLIGRAMS_PER_GRAM
from ava.fields import BIGINT_MAX
from ava.metadata.vocabulary import HoldingKind, HoldingSide
from ava.parsing.amount import (
    UNIT_MULTIPLIERS,
    AmbiguityReason,
    Ambiguous,
    AmountCaps,
    FoundAmount,
    clean_text,
    find_amounts,
)
from ava.parsing.holding_words import (
    ALWAYS_A_HOLDING,
    BALANCE_WORDS,
    CURRENCY_WORDS,
    HAVE_WORDS,
    HOLDING_KINDS,
    QUESTION_WORDS,
    SPENDING_WORDS,
    TRADE_WORDS,
    YEN_WORDS,
)
from ava.parsing.keywords import SPENDING_KEYWORDS
from ava.parsing.widths import fold_widths

ASK_KIND: Literal["ask_kind"] = "ask_kind"
MILLIGRAMS_PER_KILOGRAM = 1_000_000
JUTA_TO_MILIAR = 1000
MAX_NAME_CHARS = 200  # the holdings.name column
# A house is worth miliar: a holding is held to its column, not to an entry's Rp1 miliar.
HOLDING_CAPS = AmountCaps(rupiah=BIGINT_MAX, yen=BIGINT_MAX)
_GRAMS = re.compile(r"(\d+(?:[.,]\d+)*)\s*(kg|kilo|gram|gr|g|グラム)(?![a-z])")
# A foreign amount and its Indonesian shorthand, if any: "2 juta dolar", "dolar 1,5jt".
_SHORTHAND = "|".join(sorted(UNIT_MULTIPLIERS, key=len, reverse=True))
_FOREIGN_AMOUNT = re.compile(rf"(\d+(?:[.,]\d+)*)(?:\s?({_SHORTHAND})(?![a-z]))?")
_GLUED_AMOUNT = re.compile(r"\d[\d.,]*[a-z]*$", re.IGNORECASE)  # "5jt" at a word's end
# Land's size, "300 m2" or "300m²": the entry reader would read 300m (miliar) with a 2 left over.
_AREA = re.compile(r"(?<![\d.,])\d+(?:[.,]\d+)*\s?m[2²](?![a-z0-9])")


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


def _kind_of(cleaned: str, own_kinds: OwnKinds) -> KindFound | None:
    """The kind of the longest holding word in the text, the person's own kinds' names
    among them; a custom name, then the list's order, breaks a tie."""
    found: list[tuple[int, int, KindFound]] = [
        (len(word), -order, KindFound(kind, side))
        for order, (kind, side, words) in enumerate(HOLDING_KINDS)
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


def _decimal(token: str) -> Decimal | None:
    """ "120,50" and "120.50" are cents; "1.500" and "1,500" are thousands."""
    cents = re.search(r"[.,](\d{1,2})$", token)
    whole = token[: cents.start()] if cents else token
    digits = re.sub(r"[.,]", "", whole)
    try:
        return Decimal(f"{digits}.{cents[1]}") if cents else Decimal(digits)
    except InvalidOperation:
        return None


def _storable(amount: int) -> int | None:
    """None past bigint, so the card asks for the amount, as the entry reader does for a
    rupiah amount too big: kept, it was a 500 from Postgres when the draft was stored."""
    return amount if amount <= BIGINT_MAX else None


def _gram_number(token: str) -> Decimal | None:
    """One separator is a decimal point ("1,5 gram", and "1.500 gram" is 1.5 g too); more
    group thousands, as in money ("1.234.567", "1.234,5")."""
    if len(re.findall(r"[.,]", token)) <= 1:
        return Decimal(token.replace(",", "."))
    return _decimal(token)


def _grams(cleaned: str) -> int | None:
    match = _GRAMS.search(cleaned)
    if match is None:
        return None
    number = _gram_number(match[1])
    if number is None:
        return None
    per_unit = MILLIGRAMS_PER_KILOGRAM if match[2] in {"kg", "kilo"} else MILLIGRAMS_PER_GRAM
    return _storable(int(number * per_unit))


def _foreign_amount(cleaned: str, unit: str) -> int | None:
    match = _FOREIGN_AMOUNT.search(cleaned)
    number = _decimal(match[1]) if match else None
    if match is None or number is None:
        return None
    multiplier = UNIT_MULTIPLIERS[match[2]] if match[2] else 1
    return _storable(int((number * multiplier).scaleb(CURRENCY_DIGITS[unit])))


def _money_amount(found: list[FoundAmount]) -> FoundAmount:
    """The first amount with a unit or a currency mark, else the first: "mobil 2019 150jt"
    is a car from 2019 worth 150jt, not one worth Rp2.019."""
    marked = [amount for amount in found if not amount.is_bare]
    return marked[0] if marked else found[0]


def _typed_amount(cleaned: str, home: str, kind: HoldingKind | None) -> tuple[str, int | None]:
    found = find_amounts(_AREA.sub(" ", cleaned), HOLDING_CAPS)
    if not found:
        return home, None
    money = _money_amount(found)
    unit = money.currency.value if money.currency else home
    if isinstance(money.value, int):
        return unit, money.value
    if _is_miliar(money.value, kind):
        return unit, _storable(money.value.candidates[0] * JUTA_TO_MILIAR)
    return unit, None


def _is_miliar(value: Ambiguous, kind: HoldingKind | None) -> bool:
    """ "1,5m" for property: the entry reader offers 1.5 juta, but a house is 1.5 miliar."""
    is_unclear_unit = value.reason == AmbiguityReason.UNCLEAR_UNIT
    return is_unclear_unit and kind == HoldingKind.PROPERTY and bool(value.candidates)


def _amount(
    cleaned: str, kind: HoldingKind | None, currency: str | None, home: str
) -> tuple[str, int | None]:
    metal = METAL_OF_KIND.get(kind) if kind is not None else None
    if metal is not None:
        return metal, _grams(cleaned)
    if currency is not None:
        return currency, _foreign_amount(cleaned, currency)
    return _typed_amount(cleaned, home, kind)


# Words that are part of an amount, not of the name: "10 gram", "2 jt", "$ 300".
AMOUNT_WORDS = {"gram", "gr", "g", "kg", "kilo", "グラム", "jt", "juta", "rb", "ribu", "k", "m",
                "miliar", "$", "€", "¥"}  # fmt: skip


def _is_amount_word(word: str) -> bool:
    lowered = word.lower()
    return bool(re.search(r"\d", word)) or lowered in AMOUNT_WORDS or lowered in HAVE_WORDS


def _name_part(word: str) -> str:
    """The word as the card shows it, or "" for an amount. Japanese is written without
    spaces, so an amount glued to its end ("貯金5jt") is cut off and digits inside a
    Japanese name ("24金") are kept."""
    if not _is_japanese(word):
        return "" if _is_amount_word(word) else word
    return _GLUED_AMOUNT.sub("", word)


def _name(text: str) -> str:
    """The message as written, less a leading "aset" and the amount: what the card shows."""
    words = text.strip().split()
    if words and words[0].lower() in ALWAYS_A_HOLDING:
        words = words[1:]
    kept = [part for part in map(_name_part, words) if part]
    return (" ".join(kept) or text.strip())[:MAX_NAME_CHARS]


# The entry reader's spending words: an own kind named like one ("Kopi") isn't a holding
# word, or "kopi 25rb" would make coffee an asset (K9b). "aset kopi 25jt" still is one.
SPENDING_ITEM_WORDS = frozenset(word for words in SPENDING_KEYWORDS.values() for word in words)


def _not_spending(own_kinds: OwnKinds) -> OwnKinds:
    return tuple(
        (name, side) for name, side in own_kinds if clean_text(name) not in SPENDING_ITEM_WORDS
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
    if not is_plain and (is_question or _has_any(body, SPENDING_WORDS)):
        return None
    has_have = _has_any(body, HAVE_WORDS)
    found = _kind_of(body, own_kinds if is_plain else _not_spending(own_kinds))
    currency = _currency_of(body, is_plain or has_have)
    if not (is_plain or has_have or found or currency):
        return None
    if not is_plain and _has_any(body, TRADE_WORDS):
        return ASK_KIND
    kind = found.kind if found else None
    if kind is None and currency is not None:
        kind = HoldingKind.FOREIGN_CURRENCY
    unit, amount = _amount(_without_name(body, found), kind, currency, home)
    side = found.side if found else HoldingSide.OWNED
    custom_kind = found.custom_kind if found else None
    return HoldingRead(side, kind, unit, amount, _name(text), custom_kind)
