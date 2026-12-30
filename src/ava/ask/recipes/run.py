"""Runs a checked recipe (D155) with the entries tool's own search: one query, read only.

A recipe becomes one EntryQuery (entries/search.py) and one call to find_entries, on a
connection already scoped to the owner, as Ask's plain answers make it (ask/plain_answer.py):
so it sees only the owner's own rows, keeps every currency apart, and counts what it found.
A total also lists its biggest few, so the answer can cite them as a plain answer does.
"""

from dataclasses import dataclass
from typing import Final

from sqlalchemy.ext.asyncio import AsyncConnection

from ava.ask.plain_tokens import NAME_ENDINGS
from ava.ask.recipes.blocks import Entries, Only, Recipe, Top, check
from ava.entries.biggest_by_currency import find_biggest_in_each_currency
from ava.entries.search import EntryQuery, EntrySearch, find_entries
from ava.metadata.records import Owner

EXAMPLE_ROWS: Final = 3  # the biggest entries cited under a total, as plain answers cite


@dataclass(frozen=True)
class Counted:
    """A recipe and what its search found."""

    recipe: Recipe
    found: EntrySearch


def query_of(recipe: Recipe) -> tuple[EntryQuery, int]:
    """The one search a checked recipe stands for, and how many rows it lists."""
    entries, *filters, last = recipe
    assert isinstance(entries, Entries)  # check() refuses a recipe that doesn't start so
    names: tuple[str, ...] = ()
    category: str | None = None
    for step in filters:
        assert isinstance(step, Only)  # check() refuses anything else in the middle
        if step.field == "name":
            names = step.values
        else:
            category = step.values[0]
    is_newest = isinstance(last, Top) and last.order == "newest"
    period = entries.period
    query = EntryQuery(
        date_from=None if period is None else period.first,
        date_to=None if period is None else period.last,
        names=names,
        name_endings=NAME_ENDINGS,
        category=category,
        direction=entries.side,
        biggest_first=not is_newest,
    )
    return query, last.count if isinstance(last, Top) else EXAMPLE_ROWS


async def run_recipe(connection: AsyncConnection, owner: Owner, recipe: Recipe) -> Counted:
    """The recipe's result; RecipeRefused (from check) before any query for a wrong one.
    The biggest are each currency's own, never ranked across currencies (bug 212)."""
    check(recipe)
    query, listed = query_of(recipe)
    last = recipe[-1]
    if isinstance(last, Top) and last.order == "biggest":
        return Counted(
            recipe, await find_biggest_in_each_currency(connection, owner, query, listed)
        )
    return Counted(recipe, await find_entries(connection, owner, query, limit=listed))
