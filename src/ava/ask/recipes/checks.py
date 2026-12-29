"""Checks on each whole reading before code answers it (D155, the brief's "Wrong picks").

They work from the question's pieces again, not from how reading.py built the reading, so a
mistake in one is caught by the other:
- every word that carries meaning is used by the reading, and only once;
- what is asked fits the question's words: "kapan" gets the last time, a date; "berapa
  kali" a count; a period named is the period used, and none named is said as assumed.
The rest are answer.py's, on the results: a name must be one the owner's entries hold, the
readings left must agree, and nothing found is said in words.
"""

from collections import Counter
from collections.abc import Sequence
from typing import Final

from ava.ask.plain_tokens import Role, Token
from ava.ask.recipes.reading import PERIOD_ROLES, Asking, Read, Reading

# Each role that asks one thing, and the thing.
ASKED_BY: Final[dict[Role, Asking]] = {
    "asks_last": "last",
    "asks_count": "count",
    "list": "list",
}


def _words_used(pieces: Sequence[Token], reading: Reading) -> bool:
    """The unknown words are the names' words, once each; a category word is the reading's
    category, or a word of its one name ("makan siang")."""
    unknown = Counter(str(piece.value) for piece in pieces if piece.role == "unknown")
    categories = {str(piece.value) for piece in pieces if piece.role == "category"}
    name_words = Counter(" ".join(reading.names).split())
    for category in categories - {reading.category}:
        name_words.subtract({category.casefold(): 1})
    name_words = +name_words  # drops what was subtracted to nothing
    if unknown != name_words:
        return False
    belanja = any(piece.role == "ambiguous" and piece.value for piece in pieces)
    named = categories | {"Belanja"} if belanja else categories
    return reading.category is None or reading.category in named


def _asking_fits(pieces: Sequence[Token], reading: Reading) -> bool:
    roles = {piece.role for piece in pieces}
    if "asks_when" in roles and reading.asking != "last":
        return False
    is_biggest = any(p.role == "measure" and p.value == "biggest" for p in pieces)
    if is_biggest != (reading.asking == "biggest"):
        return False
    return all((role in roles) == (reading.asking == asked) for role, asked in ASKED_BY.items())


def _period_fits(pieces: Sequence[Token], reading: Reading) -> bool:
    """A period named is used as it is; every date is no period; none named is assumed,
    except for the last time, which looks at every date."""
    roles = {piece.role for piece in pieces}
    if "every_date" in roles or (reading.asking == "last" and not roles & PERIOD_ROLES):
        return reading.period is None and not reading.is_period_assumed
    if roles & PERIOD_ROLES:
        return reading.period is not None and not reading.is_period_assumed
    return reading.period is not None and reading.is_period_assumed


def _count_fits(pieces: Sequence[Token], reading: Reading) -> bool:
    counts = [int(piece.value) for piece in pieces if piece.role == "count"]
    if not counts:
        return True
    return reading.asking in ("biggest", "list") and counts == [reading.count]


def passes_checks(pieces: Sequence[Token], reading: Reading) -> bool:
    return (
        _words_used(pieces, reading)
        and _asking_fits(pieces, reading)
        and _period_fits(pieces, reading)
        and _count_fits(pieces, reading)
    )


def checked(read: Read) -> tuple[Reading, ...]:
    """The readings that pass every check; none if the first, the likeliest, doesn't."""
    if not read.readings or not passes_checks(read.pieces, read.readings[0]):
        return ()
    return tuple(reading for reading in read.readings if passes_checks(read.pieces, reading))
