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
# Compared after dropping dots, underscores and digits, so "yosan.admin", "yosan1" and
# "admin_01" are caught: refused if it contains the product's name, starts with "admin"
# ("starts with", so "badminton" is fine), or is a word on the list.
PRODUCT_NAME: Final = "yosan"
ADMIN_PREFIX: Final = "admin"
LEFT_OUT_WHEN_COMPARING: Final = str.maketrans("", "", "._0123456789")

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
    """Would pass for Yosan, its admin or a system word, once dots, underscores and digits go."""
    letters = username.translate(LEFT_OUT_WHEN_COMPARING)
    return (
        PRODUCT_NAME in letters or letters.startswith(ADMIN_PREFIX) or letters in REFUSED_USERNAMES
    )
