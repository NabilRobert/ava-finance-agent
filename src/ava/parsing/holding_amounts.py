"""The amount of a holding message (src/ava/parsing/holdings.py), once its kind and any
foreign currency are known: rules only, no model.

- gold and silver: grams ("10 gram", "2g", "1 kg"), as milligrams; nothing else will do.
  One separator is a decimal point ("1,5 gram"); several group thousands ("1.234.567");
- a foreign currency: its amount with cents ("120,50 dolar" is 12050), and its juta or
  ribu, read as rupiah's are ("2 juta dolar", "dolar 2 jt 500rb"). "1,5m dolar" is asked
  for: a million or a miliar;
- anything else: a typed value, read as entries are ("300jt"), in its marked currency or
  the person's home one. "1,5m" is 1.5 miliar for property, where nobody means juta.
  A number with a unit or mark beats a bare one: "mobil 2019 150jt" is worth 150jt, and
  an area ("300 m2") is never money. A holding may pass an entry's Rp1 miliar, up to its
  column's limit: "rumah 1,5 miliar".
None means the draft asks for the amount. "1e3" is never an amount, as for entries.
"""

import re
from decimal import Decimal, InvalidOperation

from ava.holdings.asset_units import CURRENCY_DIGITS, METAL_OF_KIND, MILLIGRAMS_PER_GRAM
from ava.metadata.vocabulary import HoldingKind
from ava.parsing.amount import (
    MILLION_OR_BILLION_UNIT,
    UNIT_MULTIPLIERS,
    AmbiguityReason,
    Ambiguous,
    AmountCaps,
    FoundAmount,
    find_amounts,
)
from ava.request.fields import BIGINT_MAX

MILLIGRAMS_PER_KILOGRAM = 1_000_000
JUTA_TO_MILIAR = 1000
# A house is worth miliar: a holding is held to its column, not to an entry's Rp1 miliar.
HOLDING_CAPS = AmountCaps(rupiah=BIGINT_MAX, yen=BIGINT_MAX)
_GRAMS = re.compile(r"(\d+(?:[.,]\d+)*)\s*(kg|kilo|gram|gr|g|グラム)(?![a-z])")
# A foreign amount and its Indonesian shorthand, if any, with a lower part: "2 juta dolar",
# "dolar 1,5jt", "dolar 2 jt 500rb". "m" is read only to be refused: a million or a miliar.
_SHORTHAND = "|".join([*sorted(UNIT_MULTIPLIERS, key=len, reverse=True), MILLION_OR_BILLION_UNIT])
_FOREIGN_AMOUNT = re.compile(
    rf"(?P<number>\d+(?:[.,]\d+)*)"
    rf"(?:\s?(?P<unit>{_SHORTHAND})(?![a-z])(?:\s?\d+(?:\s?(?:{_SHORTHAND})(?![a-z]))?)?)?"
)
# "1e3" is no amount to the entry reader ("kopi 1e3" has none); without this, the gram
# and dollar readers took the digits after the "e": "emas 1e3 gram" was 3 g.
_SCIENTIFIC = re.compile(r"\d+(?:[.,]\d+)*e[+-]?\d+")
# Land's size, "300 m2" or "300m²": the entry reader would read 300m (miliar) with a 2 left over.
_AREA = re.compile(r"(?<![\d.,])\d+(?:[.,]\d+)*\s?m[2²](?![a-z0-9])")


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


def _shorthand_amount(written: str) -> Decimal | None:
    """ "2 jt 500rb" in whole units, read as the entry reader reads rupiah: "1,5m" or a lower
    part as big as the unit ("2 jt 1500rb") is unclear, so None."""
    found = find_amounts(written, HOLDING_CAPS)
    if len(found) != 1 or not isinstance(found[0].value, int):
        return None
    return Decimal(found[0].value)


def _foreign_amount(cleaned: str, unit: str) -> int | None:
    match = _FOREIGN_AMOUNT.search(cleaned)
    if match is None:
        return None
    is_shorthand = match["unit"] is not None
    number = _shorthand_amount(match[0]) if is_shorthand else _decimal(match["number"])
    if number is None:
        return None
    return _storable(int(number.scaleb(CURRENCY_DIGITS[unit])))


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


def read_amount(
    cleaned: str, kind: HoldingKind | None, currency: str | None, home: str
) -> tuple[str, int | None]:
    """The unit and the amount in it, in minor units: milligrams, cents or whole rupiah."""
    cleaned = _SCIENTIFIC.sub(" ", cleaned)
    metal = METAL_OF_KIND.get(kind) if kind is not None else None
    if metal is not None:
        return metal, _grams(cleaned)
    if currency is not None:
        return currency, _foreign_amount(cleaned, currency)
    return _typed_amount(cleaned, home, kind)
