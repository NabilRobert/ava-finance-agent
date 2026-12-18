"""Applies a person's home currency to what read_message found (D39). Pure: no I/O.

read_message leaves plain digits ("makan 1200") without a currency. This module
fills in the home currency, and holds the two cases where a person whose home is
yen needs different handling from the rupiah rules:

- a bare small number ("kopi 500") is ¥500, offered as a draft to confirm, not
  the rupiah question "Rp500 or Rp500.000?";
- a plain number over MAX_ENTRY_YEN is refused, though it fits the rupiah limit;
- several amounts are offered as written ("kopi 500 roti 300": ¥500 or ¥300), and amounts
  that name different currencies ("rp 50.000 1200") ask which currency was meant.

A mark in the message ("Rp", "¥") and implied rupiah ("25rb") are left as read:
the text decided, and the draft shows the currency so the person confirms it.
"""

from dataclasses import replace
from typing import Final

from ava.parsing.amount import (
    MAX_ENTRY_RUPIAH,
    MAX_ENTRY_YEN,
    AmbiguityReason,
    Ambiguous,
    Currency,
    FoundAmount,
    parse_amount,
    read_one_amount,
)
from ava.parsing.message import AmbiguousEntry, ParsedEntry

MAX_ENTRY_BY_CURRENCY: Final[dict[Currency, int]] = {
    Currency.IDR: MAX_ENTRY_RUPIAH,
    Currency.JPY: MAX_ENTRY_YEN,
}

type ReadEntry = ParsedEntry | AmbiguousEntry


def apply_home_currency(result: ReadEntry, home: Currency) -> ReadEntry:
    """The entry in a definite currency: the one the text names, or else `home`."""
    if result.currency is not None:
        return result
    if home is Currency.IDR:
        return replace(result, currency=Currency.IDR)
    if isinstance(result, ParsedEntry):
        return _written_in_yen(result)
    return _asked_in_yen(result)


def _written_in_yen(entry: ParsedEntry) -> ReadEntry:
    if entry.amount_minor <= MAX_ENTRY_YEN:
        return replace(entry, currency=Currency.JPY)
    refusal = Ambiguous(AmbiguityReason.OVER_LIMIT)
    return AmbiguousEntry(
        refusal,
        entry.direction,
        entry.category,
        entry.description,
        Currency.JPY,
        said_date=entry.said_date,
        said_time=entry.said_time,
    )


def _asked_in_yen(entry: AmbiguousEntry) -> ReadEntry:
    if entry.currencies_disagree:
        # "beli rp 50.000 1200": one amount is rupiah, one has no mark. Calling both yen
        # would offer Rp50.000 as ¥50,000, so the person says which currency they meant.
        unclear = Ambiguous(AmbiguityReason.UNCLEAR_CURRENCY)
        return replace(entry, ambiguity=unclear, currency=Currency.JPY)
    literal = _literal_if_small(entry.ambiguity)
    if isinstance(literal, int):
        return ParsedEntry(
            literal,
            entry.direction,
            entry.category,
            entry.description,
            Currency.JPY,
            said_date=entry.said_date,
            said_time=entry.said_time,
        )
    # Several bare amounts are offered as written: "500" is ¥500 at a yen home, never the
    # rupiah habit's 500.000. Only for SEVERAL_AMOUNTS: any other doubt keeps its own
    # candidates, and a foreign currency ("makan 100 usd") has none, so it stays refused.
    is_several = entry.ambiguity.reason is AmbiguityReason.SEVERAL_AMOUNTS
    readings = entry.literal_candidates if is_several else entry.ambiguity.candidates
    within_limit = tuple(candidate for candidate in readings if candidate <= MAX_ENTRY_YEN)
    ambiguity = Ambiguous(entry.ambiguity.reason, within_limit)
    return replace(entry, ambiguity=ambiguity, currency=Currency.JPY)


def parse_amount_in(text: str, currency: Currency) -> int | Ambiguous | None:
    """A corrected amount (✏️) for a draft in `currency`.

    A rupiah draft reads rupiah as always. A yen draft reads plain digits as yen,
    with no minimum, and asks about rupiah shorthand or an Rp mark ("35rb").
    """
    if currency is Currency.IDR:
        return parse_amount(text)
    found = read_one_amount(text)
    if not isinstance(found, FoundAmount):
        return found
    if found.currency is Currency.IDR:
        return Ambiguous(AmbiguityReason.UNCLEAR_CURRENCY)
    value = found.value
    if isinstance(value, Ambiguous):
        return _literal_if_small(value)
    return Ambiguous(AmbiguityReason.OVER_LIMIT) if value > MAX_ENTRY_YEN else value


def _literal_if_small(ambiguity: Ambiguous) -> int | Ambiguous:
    """ "500" on a yen draft is ¥500: the literal reading, as for a new yen draft."""
    is_small_bare_number = ambiguity.reason is AmbiguityReason.BELOW_MIN_UNITLESS
    if is_small_bare_number and ambiguity.candidates:
        return ambiguity.candidates[0]
    return ambiguity
