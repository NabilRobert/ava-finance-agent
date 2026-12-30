"""Entries the parser lost or put on the wrong side (bugs 237-247): each now drafts as what
it is, or asks. Every message is made up."""

import pytest

from ava.parsing.amount import AmbiguityReason
from ava.parsing.message import AmbiguousEntry, ParsedEntry, read_message


def _entry(message: str) -> ParsedEntry:
    entry = read_message(message)
    assert isinstance(entry, ParsedEntry)
    return entry


@pytest.mark.parametrize(
    ("message", "amount"),
    [("sarapan di rm sederhana 32.000", 32_000), ("makan siang rm padang 25rb", 25_000)],
)
def test_rm_away_from_a_number_is_a_restaurant(message: str, amount: int) -> None:
    assert _entry(message).amount_minor == amount  # rumah makan, not ringgit (bug 237)


@pytest.mark.parametrize("message", ["beli kopi 15 rm", "rm 50 buat oleh2"])
def test_rm_beside_a_number_is_still_ringgit(message: str) -> None:
    entry = read_message(message)
    assert isinstance(entry, AmbiguousEntry)
    assert entry.ambiguity.reason == AmbiguityReason.FOREIGN_CURRENCY
