"""Keeps a long message within what Telegram takes in one message.

Telegram refuses a text over 4,096 characters (counted in UTF-16, like entity offsets), so
a message that grows with the person's data, /aset's holdings or an answer's figures,
would never arrive, or an answer would stop half-shown. Such a message is built from a
number of its items (rows, box lines), and `most_that_fit` finds the most that fit; the
builder says what was left out.
"""

from collections.abc import Callable

from aiogram.utils.formatting import Text

from ava.request_fields import MAX_MESSAGE_CHARS
from bot.cell import UNIT_BYTES, UTF16


def fits(content: Text) -> bool:
    text, _ = content.render()
    return len(text.encode(UTF16)) // UNIT_BYTES <= MAX_MESSAGE_CHARS


def most_that_fit(build: Callable[[int], Text], count: int) -> Text:
    """The message built with all `count` items, or with as many as fit (none at least).

    `build(shown)` makes the message from its first `shown` items; more items never make
    it shorter, so a binary search finds the most in a few builds.
    """
    whole = build(count)
    if fits(whole):
        return whole
    fitting, too_many = 0, count
    while too_many - fitting > 1:
        middle = (fitting + too_many) // 2
        if fits(build(middle)):
            fitting = middle
        else:
            too_many = middle
    return build(fitting)
