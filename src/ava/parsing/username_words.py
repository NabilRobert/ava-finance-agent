""" "username citra" in either chat (D144): the one word that sets a Yosan username, read by
code, never by a model. The same word in every language, and on Telegram "/username citra"
too. Only this word sets one, so "kopi 25rb", "bantuan" or a plan's code is never taken as
the answer to "choose a username".
"""

import re
from typing import Final

USERNAME_WORD: Final = "username"
# The word alone, or with what to set; "/username@yosan_bot" is how Telegram writes a
# command tapped in a group-style menu. DOTALL: a line break typed in the name reaches Ava,
# which refuses it, instead of hiding the rest.
_USERNAME_MESSAGE: Final = re.compile(
    rf"\s*/?{USERNAME_WORD}(?:@\w+)?(?:(?::\s*|\s+)(?P<typed>.*?))?:?\s*",
    re.IGNORECASE | re.DOTALL,
)


def read_username_word(text: str) -> str | None:
    """What follows the word ("" for the word alone); None when the message isn't it."""
    found = _USERNAME_MESSAGE.fullmatch(text)
    if found is None:
        return None
    return found.group("typed") or ""
