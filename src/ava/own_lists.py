"""The rules a person's own lists share: their categories (D60) and asset kinds (D61).

One copy, so a rule added for one list holds for the other (a name that looks like a card
number was once refused for kinds but kept for categories). What differs stays in each
list's module: its table and owner, its fixed names, its icons and its limit.
"""

from collections.abc import Collection
from typing import Final

from ava.change_problems import ChangeProblemError
from ava.parsing.sensitive import looks_sensitive

# The colour families the web builds an own item's look from (web/src/lib/categories.ts).
COLOURS: Final = ("gold", "teal", "red", "blue", "pink", "mint")


def check_name(name: str, max_chars: int, fixed_names: Collection[str]) -> None:
    """A tidied name fits, holds no card or account number, and isn't a fixed item's."""
    if not name or len(name) > max_chars:
        raise ChangeProblemError("bad_name")
    if looks_sensitive(name):
        raise ChangeProblemError("sensitive_number")
    if name.casefold() in fixed_names:
        raise ChangeProblemError("name_is_fixed")


def check_look(colour: str, icon: str, icons: Collection[str]) -> None:
    if colour not in COLOURS:
        raise ChangeProblemError("unknown_colour")
    if icon not in icons:
        raise ChangeProblemError("unknown_icon")
