"""The rules a person's own lists share: their categories (D60) and asset kinds (D61).

One copy, so a rule added for one list holds for the other (a name that looks like a card
number was once refused for kinds but kept for categories). What differs stays in each
list's module: its table and owner, its fixed names, its icons and its limit.

Adds and renames take turns per owner (`take_turn`): the cap is counted and the name looked
up before the insert, so two at once would both pass at 19, and the same name twice would
hit the unique index as an error instead of `name_taken`. Kind deletions take turns too
(custom_holding_kinds.delete_kind says why).
"""

import uuid
from collections.abc import Collection
from typing import Final

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.lists.change_problems import ChangeProblemError
from ava.parsing.sensitive import looks_sensitive

# The colour families the web builds an own item's look from (web/src/lib/categories.ts).
COLOURS: Final = ("gold", "teal", "red", "blue", "pink", "mint")

# A transaction-scoped advisory lock: released at commit or rollback, so nothing is left held.
TAKE_TURN = text("SELECT pg_advisory_xact_lock(hashtextextended(:list_key, 0))")


async def take_turn(connection: AsyncConnection, list_name: str, owner_id: uuid.UUID) -> None:
    """Waits until no other transaction is adding to or renaming in this owner's list."""
    await connection.execute(TAKE_TURN, {"list_key": f"{list_name}:{owner_id}"})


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
