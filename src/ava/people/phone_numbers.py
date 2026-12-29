"""Reads a typed phone number into one form, E.164: "+", the country code and the number
(D153). "0812-3456-7890", "62 812…" and "+62 812…" are the same number.

Only its shape is checked, not whether it exists: nobody is sent a code, and the pages say to
check it. So the libphonenumber library's tables of every country aren't worth carrying.
"""

import re
from typing import Final, Literal

from ava.parsing.typed_words import normal_word

type NumberProblem = Literal["not_a_number", "too_short", "too_long", "no_country"]
"""Why it can't be used: other signs in it, too few or too many digits, or neither 0 nor a
country code in front."""

HOME_CODE: Final = "62"  # Indonesia: what a leading 0 stands for
ABROAD_PREFIX: Final = "00"  # dialled for "+" in most countries
MIN_DIGITS: Final = 9  # with the country code; Indonesia's shortest numbers have 9
MAX_DIGITS: Final = 15  # E.164's limit
SEPARATORS: Final = re.compile(r"[\s().\-\u2010-\u2015/]+")
LOOKS_LIKE_ONE: Final = re.compile(r"\+?[0-9]+")


def _joined(typed: str) -> str:
    return SEPARATORS.sub("", normal_word(typed))


def is_only_digits(typed: str) -> bool:
    """Whether a message is nothing but digits, "+" and what people put between them."""
    return LOOKS_LIKE_ONE.fullmatch(_joined(typed)) is not None


def read_number(typed: str) -> tuple[str | None, NumberProblem | None]:
    """The number in E.164, or None and why not. One of the two is always None."""
    joined = _joined(typed)
    if LOOKS_LIKE_ONE.fullmatch(joined) is None:
        return None, "not_a_number"
    digits = _with_country(joined)
    if digits is None:
        return None, "no_country"
    if len(digits) < MIN_DIGITS:
        return None, "too_short"
    if len(digits) > MAX_DIGITS:
        return None, "too_long"
    return f"+{digits}", None


def _with_country(joined: str) -> str | None:
    """The digits from the country code on; None when there is none. "+62 0812…" has a 0 too
    many, as people write it, and it goes."""
    if joined.startswith("+"):
        digits = joined.removeprefix("+")
    elif joined.startswith(ABROAD_PREFIX):
        digits = joined.removeprefix(ABROAD_PREFIX)
    elif joined.startswith("0"):
        digits = HOME_CODE + joined.removeprefix("0")
    elif joined.startswith(HOME_CODE):
        digits = joined
    else:
        return None
    if digits.startswith(f"{HOME_CODE}0"):
        digits = HOME_CODE + digits.removeprefix(f"{HOME_CODE}0")
    return None if digits.startswith("0") else digits
