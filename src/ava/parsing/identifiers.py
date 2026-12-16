"""Spots a vehicle's plate or a certificate's number in a holding's text, so neither is kept
(AS3: "No plate or certificate numbers are kept").

A holding names things that carry identifiers: a car, a house, a plot of land. The card
and account check (sensitive.py) doesn't see them, because they're short or mix letters
and digits. Like that check, this errs towards refusing: a retyped name costs little.

- A plate: an Indonesian region code, 1 to 4 digits, then 1 to 3 letters ("B 1234 XYZ").
  The code must be a real one, not right after a number, and the letters not a unit or an
  amount word, so "rp 5 jt", "e 10 gr" and "300 m2 di Bogor" stay amounts and sizes.
- A certificate: its word (SHM, SHGB, BPKB, STNK, AJB, sertifikat), maybe "no" or "nomor",
  then a number of 3 or more digits, maybe after a letter or two ("BPKB M-01234567").
"""

import re
from typing import Final

from ava.parsing.sensitive import looks_sensitive

# Indonesian plate region codes (TNKB).
PLATE_REGIONS: Final = frozenset(
    "A B D E F G H K L M N P R S T W Z AA AB AD AE AG BA BB BD BE BG BH BK BL BM BN BP "
    "DA DB DD DE DG DH DK DL DM DN DR DT EA EB ED KB KH KT KU PA PB PG".split()
)
# Letters after a number that make it an amount or a size, not a plate.
AMOUNT_WORDS: Final = frozenset("jt rb k gr g kg mg m cm km ha ml l cc".split())

_PLATE = re.compile(
    r"(?<![^\W\d_])(?<!\d)(?<!\d\s)([A-Za-z]{1,2})[\s-]?(\d{1,4})[\s-]?([A-Za-z]{1,3})(?![^\W_])"
)
_CERTIFICATE = re.compile(
    r"\b(?:shm|shgb|shgu|bpkb|stnk|ajb|sertifikat|sertipikat|certificate)\b"
    r"\W{0,3}(?:no(?:mor)?\b\.?\W{0,3})?[A-Za-z]{0,2}\W?\d{3,}",
    re.IGNORECASE,
)


# Words that come before the block or unit of an address: "blok A 5 no 12" is a house,
# though it has a plate's shape (a region letter, digits, letters).
_AFTER_AN_ADDRESS_WORD = re.compile(
    r"\b(?:blok|blk|kav|kavling|tower|unit|lantai|lt|gang|gg)\.?\s*$", re.IGNORECASE
)


def _has_plate(text: str) -> bool:
    for found in _PLATE.finditer(text):
        region, _digits, letters = found.groups()
        if region.upper() not in PLATE_REGIONS or letters.lower() in AMOUNT_WORDS:
            continue
        if _AFTER_AN_ADDRESS_WORD.search(text[: found.start()]):
            continue
        return True
    return False


def looks_like_an_identifier(text: str) -> bool:
    return _has_plate(text) or _CERTIFICATE.search(text) is not None


def holding_text_is_sensitive(text: str) -> bool:
    """What a holding's name, description or drafted message may not hold: a card or account
    number (PR3), a plate or a certificate number (AS3)."""
    return looks_sensitive(text) or looks_like_an_identifier(text)
