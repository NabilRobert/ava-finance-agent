"""The blocks of a question recipe and the checker that refuses a wrong one (D155).

A recipe is a few steps, each one block: `Entries` picks the owner's entries for a period
and side, `Only` keeps those with one of some names or in one category, and it ends in
`Total` (the totals per currency) or `Top` (the biggest or newest few). They are the
entries tool's own pieces (entries/search.py: EntryQuery), named so a recipe reads as what
it does. The spike that chose them (docs/spikes/question-blocks.md, on spike/question-
blocks) found that these four express most money questions in the dev set.

`check` refuses a recipe before anything runs, saying why in words: no rows to start from,
a step after the end, the same filter twice, too many steps or names. No block saves,
changes or deletes anything, so the worst a recipe that passes can do is answer wrongly.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Final, Literal

from ava.ask.plain_periods import Period
from ava.entries.search import MAX_ENTRY_ROWS
from ava.metadata.vocabulary import EntryDirection

MAX_STEPS: Final = 8  # the brief's step limit: a longer recipe is refused
MAX_NAMES: Final = 5  # "grab, gojek, maxim…": more is a list, not a question


@dataclass(frozen=True)
class Entries:
    """The owner's entries: of the period (None: every date) and side (None: both)."""

    period: Period | None
    side: EntryDirection | None = EntryDirection.SPENDING


@dataclass(frozen=True)
class Only:
    """Keeps entries with any of the names in their name, or in the one category given."""

    field: Literal["name", "category"]
    values: tuple[str, ...]


@dataclass(frozen=True)
class Total:
    """The totals per currency, over every entry kept."""


@dataclass(frozen=True)
class Top:
    """The first `count` entries kept, biggest first (within each currency) or newest first."""

    count: int
    order: Literal["biggest", "newest"] = "biggest"


type Step = Entries | Only | Total | Top
type Recipe = tuple[Step, ...]


class RecipeRefused(ValueError):
    """A recipe that can't run, and why, in words."""


def check(recipe: Sequence[Step]) -> None:
    """Nothing when the recipe can run; RecipeRefused saying what is wrong otherwise."""
    if not 2 <= len(recipe) <= MAX_STEPS:
        raise RecipeRefused(f"a recipe has 2 to {MAX_STEPS} steps, this one {len(recipe)}")
    first, *middle, last = recipe
    if not isinstance(first, Entries):
        raise RecipeRefused("a recipe starts by picking entries")
    if not isinstance(last, Total | Top):
        raise RecipeRefused("a recipe ends in a total or the top few")
    fields: set[str] = set()
    for number, step in enumerate(middle, start=2):
        if not isinstance(step, Only):
            raise RecipeRefused(f"step {number}: only filters may come between start and end")
        _check_only(number, step, fields)
    if isinstance(last, Top) and not 1 <= last.count <= MAX_ENTRY_ROWS:
        raise RecipeRefused(f"the top few is 1 to {MAX_ENTRY_ROWS}, not {last.count}")


def _check_only(number: int, step: Only, fields: set[str]) -> None:
    if step.field in fields:
        raise RecipeRefused(f"step {number}: entries are kept by {step.field} once")
    fields.add(step.field)
    values = [value for value in step.values if value.strip()]
    if not values or len(values) != len(step.values):
        raise RecipeRefused(f"step {number}: every {step.field} kept must be named")
    if step.field == "category" and len(values) != 1:
        raise RecipeRefused(f"step {number}: entries are kept by one category")
    if len(values) > MAX_NAMES:
        raise RecipeRefused(f"step {number}: at most {MAX_NAMES} names, not {len(values)}")
