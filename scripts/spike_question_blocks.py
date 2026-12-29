"""Spike (spike/question-blocks): can about a dozen tested blocks express the dev questions?

A recipe is a list of steps, each one block and its arguments, stored as data
(scripts/spike_question_recipes.json). This file says what each block takes and gives,
and `check` refuses a recipe before anything runs: an unknown block or argument, a step
whose input doesn't fit, more than MAX_STEPS. scripts/spike_question_steps.py runs them;
scripts/spike_question_run.py runs every dev question's recipe and compares.

The blocks are Ask's existing pieces taken apart, not a second system. Each says which:
`entries` is entries/search.py: EntryQuery with find_entries, its periods from
ask/plain_periods.py; `holdings` is ask/holdings.py: holdings_for_model's lines. Here they
read rows in memory instead of the database, which is all a spike about expressing
questions needs. Amounts stay apart by currency, as everywhere in Yosan.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from typing import Literal

from ava.ask.plain_periods import Period

MAX_STEPS = 8  # the brief's step limit: a recipe longer than this is refused

type ValueType = Literal["entry_rows", "holding_rows", "groups", "amounts", "ranked"]
type Value = Rows | Groups | Amounts | Ranked
type StepArguments = Mapping[str, object]


@dataclass(frozen=True)
class Row:
    """One entry, or one holding line (its value as the amount, owned or owed as the side)."""

    name: str
    amount: int  # minor units
    currency: str
    day: date
    side: str  # spending | income for entries; owned | owed for holdings
    category: str  # the category of an entry, the kind of a holding
    scope: str  # personal | business


@dataclass(frozen=True)
class Rows:
    rows: tuple[Row, ...]
    period: Period | None  # None for holdings, which have no period


@dataclass(frozen=True)
class Groups:
    groups: dict[str, tuple[Row, ...]]


@dataclass(frozen=True)
class Amounts:
    """Totals per currency; `found` is how many rows went in, so none found is never "Rp0"."""

    by_currency: dict[str, int]
    found: int


@dataclass(frozen=True)
class Ranked:
    """Group names, biggest total first, within each currency."""

    by_currency: dict[str, list[str]]


@dataclass(frozen=True)
class Data:
    today: date
    entries: tuple[Row, ...]
    holdings: dict[str, tuple[Row, ...]]  # by day, "today" for the current values


class RecipeRefused(ValueError):
    """A recipe that can't run: what was wrong, in words."""


@dataclass(frozen=True)
class Block:
    """What a block takes and gives, and the arguments it allows."""

    gives: Mapping[ValueType | None, ValueType]  # input type (None: a source) to output type
    arguments: Mapping[str, frozenset[str] | None]  # None: any value


ROW_FIELDS = frozenset({"name", "category", "side"})  # scope is the source's to choose
GROUP_KEYS: Mapping[ValueType, frozenset[str]] = {
    "entry_rows": frozenset({"category", "name", "day", "weekday", "month", "side"}),
    "holding_rows": frozenset({"category", "side"}),
}

BLOCKS: Mapping[str, Block] = {
    "entries": Block(
        {None: "entry_rows"},
        {"period": None, "side": frozenset({"spending", "income", "both"}), "scope": None},
    ),
    "holdings": Block({None: "holding_rows"}, {"day": None, "scope": None}),
    "only": Block(
        {"entry_rows": "entry_rows", "holding_rows": "holding_rows"},
        {"field": ROW_FIELDS, "values": None},
    ),
    "group": Block({"entry_rows": "groups", "holding_rows": "groups"}, {"by": None}),
    "total": Block({"entry_rows": "amounts", "holding_rows": "amounts", "groups": "ranked"}, {}),
    "average": Block({"entry_rows": "amounts"}, {"per": frozenset({"entry", "day"})}),
    "top": Block(
        {"entry_rows": "entry_rows", "holding_rows": "holding_rows", "ranked": "ranked"},
        {"n": None, "order": frozenset({"biggest", "newest"})},
    ),
    "net": Block(
        {"entry_rows": "amounts", "holding_rows": "amounts"}, {"plus": None, "minus": None}
    ),
    "repeats": Block({"entry_rows": "entry_rows"}, {"same_amount": frozenset({"yes", "no"})}),
}


def check(steps: Sequence[StepArguments]) -> ValueType:
    """The recipe's result type; RecipeRefused when any step doesn't fit."""
    if not 0 < len(steps) <= MAX_STEPS:
        raise RecipeRefused(f"a recipe has 1 to {MAX_STEPS} steps, this one {len(steps)}")
    current: ValueType | None = None
    for number, step in enumerate(steps, start=1):
        current = _checked_step(number, step, current)
    if current is None:
        raise RecipeRefused("the recipe gives nothing")
    return current


def _checked_step(number: int, step: StepArguments, current: ValueType | None) -> ValueType:
    name = str(step.get("block"))
    block = BLOCKS.get(name)
    if block is None:
        raise RecipeRefused(f"step {number}: no block named {name!r}")
    if current not in block.gives:
        raise RecipeRefused(f"step {number}: {name} can't take {current or 'nothing'}")
    for argument, value in step.items():
        _check_argument(number, name, block, argument, value)
    if name == "group" and current is not None and step.get("by") not in GROUP_KEYS[current]:
        raise RecipeRefused(f"step {number}: {current} can't be grouped by {step.get('by')!r}")
    if name == "top" and step.get("order") == "newest" and current != "entry_rows":
        raise RecipeRefused(f"step {number}: only entries have dates to sort by")
    return block.gives[current]


def _check_argument(number: int, name: str, block: Block, argument: str, value: object) -> None:
    if argument == "block":
        return
    if argument not in block.arguments:
        raise RecipeRefused(f"step {number}: {name} takes no {argument!r}")
    allowed = block.arguments[argument]
    if allowed is not None and value not in allowed:
        raise RecipeRefused(f"step {number}: {name}'s {argument} can't be {value!r}")
