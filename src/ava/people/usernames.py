"""What a Yosan username may be (D144): the one rule the web, the chats and Ava share.

3 to 20 characters: letters a-z, digits, a dot or an underscore, starting with a letter.
Kept in lower case, so "Citra" and "citra" are one name; the database's unique index on
lower(yosan_username) (migration 0082) is what finally keeps two people apart, and its
check repeats the pattern below. Some words are refused, so nobody passes for Yosan or its
admin. No username is written anywhere but the person's own `users` row.
"""

import re
from typing import Final, Literal

MIN_LENGTH: Final = 3
MAX_LENGTH: Final = 20
# Migration 0082's check has the same pattern, as migrations don't import the app.
USERNAME_PATTERN: Final = re.compile(r"[a-z][a-z0-9._]{2,19}")
# Words that would pass for Yosan's staff or a system word; "yosan" and "admin..." are caught
# by the rules below instead.
REFUSED_USERNAMES: Final = frozenset(
    {
        "admin",
        "administrator",
        "ava",
        "bantuan",
        "help",
        "moderator",
        "official",
        "resmi",
        "root",
        "staff",
        "support",
        "system",
        "telegram",
        "whatsapp",
    }
)
# Compared twice, refused if either matches: once with dots, underscores and digits
# dropped, so "yosan.admin", "yosan1" and "admin_01" are caught; once with the digits that
# pass for letters read as those letters, so "y0san" and "adm1n" are too (bug 185). Refused
# if it contains the product's name, starts with "admin" ("starts with", so "badminton" is
# fine), or is a word on the list. Misspellings such as "yossan" stay allowed: the tag always
# tells people apart.
PRODUCT_NAME: Final = "yosan"
ADMIN_PREFIX: Final = "admin"
LEFT_OUT_WHEN_COMPARING: Final = str.maketrans("", "", "._0123456789")
# 1 passes for both i and l, so it is read each way.
LOOKALIKE_LETTERS: Final = {"0": "o", "1": "il", "3": "e", "4": "a", "5": "s"}

type UsernameProblem = Literal[
    "too_short", "too_long", "not_a_letter_first", "bad_characters", "refused"
]


def typed_username(typed: str) -> str:
    """What someone typed, as a username is kept: trimmed, without a leading @, lower case."""
    return typed.strip().removeprefix("@").lower()


def username_problem(username: str) -> UsernameProblem | None:
    """Why `username` (already through `typed_username`) can't be one; None when it can."""
    if len(username) < MIN_LENGTH:
        return "too_short"
    if len(username) > MAX_LENGTH:
        return "too_long"
    if not username[0].isascii() or not username[0].isalpha():
        return "not_a_letter_first"
    if USERNAME_PATTERN.fullmatch(username) is None:
        return "bad_characters"
    if is_refused(username):
        return "refused"
    return None


def is_refused(username: str) -> bool:
    """Would pass for Yosan, its admin or a system word, read either way."""
    return any(_is_refused_word(letters) for letters in _ways_to_read(username))


def _ways_to_read(username: str) -> set[str]:
    """Its letters with the digits dropped, and with each lookalike digit read as a letter."""
    read_as_letters = {username}
    for digit, letters in LOOKALIKE_LETTERS.items():
        read_as_letters = {
            each.replace(digit, letter) for each in read_as_letters for letter in letters
        }
    return {each.translate(LEFT_OUT_WHEN_COMPARING) for each in {username, *read_as_letters}}


def _is_refused_word(letters: str) -> bool:
    return (
        PRODUCT_NAME in letters or letters.startswith(ADMIN_PREFIX) or letters in REFUSED_USERNAMES
    )
