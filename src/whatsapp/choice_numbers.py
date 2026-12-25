"""Reads a number typed to pick from one of Yosan's numbered lists on WhatsApp: an amount's
readings, a setup answer or a category after "3".

One reader for all three, so none can crash on a long run of digits: Python's int() refuses
a decimal string past 4,300 digits with a ValueError, which would answer WAHA with a 500
and get the message sent again. Any longer number is no choice, and each caller reads it as
it would read a message that isn't a number.
"""

from typing import Final

# The longest list is a draft's categories: the built-ins and up to 20 of a person's own
# (MAX_CUSTOM_CATEGORIES), so three digits is room to spare.
MAX_CHOICE_DIGITS: Final = 3


def read_choice_number(text: str) -> int | None:
    """The whole number `text` is, at most three decimal digits of any script (a Japanese
    keyboard's full-width two, U+FF12, is 2); None for anything else, a longer number included.

    isdecimal, not isdigit: "²" is a digit to isdigit, but int() refuses it.
    """
    if not text.isdecimal() or len(text) > MAX_CHOICE_DIGITS:
        return None
    return int(text)
