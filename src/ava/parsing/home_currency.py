"""Applies a person's home currency to what read_message found (D39). Pure: no I/O.

read_message leaves plain digits ("makan 1200") without a currency. This module
fills in the home currency, and holds the two cases where a person whose home is
yen needs different handling from the rupiah rules:

- a bare small number ("kopi 500") is ¥500, offered as a draft to confirm, not
  the rupiah question "Rp500 or Rp500.000?";
- a plain number over MAX_ENTRY_YEN is refused, though it fits the rupiah limit.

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
    return AmbiguousEntry(refusal, entry.direction, entry.category, entry.description, Currency.JPY)


def _asked_in_yen(entry: AmbiguousEntry) -> ReadEntry:
    ambiguity = entry.ambiguity
    is_small_bare_number = ambiguity.reason is AmbiguityReason.BELOW_MIN_UNITLESS
    if is_small_bare_number and ambiguity.candidates:
        # The literal reading comes first ("kopi 500" → 500, 500000): yen has no
        # "thousands left off" habit, so the literal one is the yen amount.
        literal = ambiguity.candidates[0]
        return ParsedEntry(
            literal, entry.direction, entry.category, entry.description, Currency.JPY
        )
    within_limit = tuple(
        candidate for candidate in ambiguity.candidates if candidate <= MAX_ENTRY_YEN
    )
    return replace(
        entry, ambiguity=Ambiguous(ambiguity.reason, within_limit), currency=Currency.JPY
    )
