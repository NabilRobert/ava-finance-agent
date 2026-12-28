"""Which category an entry goes in (D31, D123), in one order for drafts from a message or the form:

1. what the owner taught Yosan: their corrections, then the model guesses they kept
   (taught_words.py);
2. the name of one of the owner's own categories inside the entry's name (D60): "makanan
   kucing" goes in their "Kucing", not Belanja;
3. the starter word lists (parsing/starter_words.py), for income its salary words;
4. for spending the lists can't place, words 3 or more people agree on (shared_words.py, D81);
5. then a model's guess from the entry's name (categoriser.py), choosing from the built-ins
   and the owner's own categories (D60);
6. otherwise Lainnya.

The person can always change it on the draft; a change is remembered for next time, and so
is a guess they keep (D123).
"""

from dataclasses import dataclass
from datetime import UTC, date, datetime
from typing import TYPE_CHECKING

from sqlalchemy.ext.asyncio import AsyncConnection

from ava.entries.categoriser import Categoriser
from ava.entries.custom_categories import choices_for, custom_names
from ava.entries.shared_words import shared_category
from ava.entries.taught_words import keys_of, remembered_category
from ava.limits.budget import add_spend, ensure_budget, ensure_fair_share
from ava.metadata.records import Owner
from ava.metadata.vocabulary import EntryDirection, StepKind
from ava.parsing.keywords import DEFAULT_SPENDING_CATEGORY
from ava.parsing.message import Direction, read_category
from ava.parsing.name_matching import fold_name, phrase_in_name
from ava.parsing.starter_words import starter_category
from ava.plans.gratis_share import ensure_gratis_share_for
from ava.request.gates import RefusedError
from ava.request.recording import Recorder, StepFailedError

if TYPE_CHECKING:
    from ava.limits.rate_limits import PersonLimits


@dataclass(frozen=True)
class Categorising:
    """What choosing a category needs beyond the entry: the model, if any, and the cap."""

    categoriser: Categoriser | None
    monthly_budget_usd: float
    # The person's entry limit (D38, rule 12), counted when a draft is made; None in tests.
    limits: "PersonLimits | None" = None
    # When plans start (D129): Gratis guesses then stay within the Gratis half. None: never.
    plans_start_on: date | None = None


@dataclass(frozen=True)
class Entry:
    owner: Owner
    name: str
    direction: EntryDirection


@dataclass(frozen=True)
class Chosen:
    """The category chosen, and whether it is the model's guess (kept, it is learned)."""

    category: str
    is_guess: bool = False


async def own_category_in(
    connection: AsyncConnection, owner: Owner, name: str, direction: EntryDirection
) -> str | None:
    """The owner's own category whose name is in the entry's name, the longest first."""
    own = {
        fold_name(category): category
        for category in await custom_names(connection, owner, direction)
    }
    found = phrase_in_name(name, set(own))
    return None if found is None else own[found]


async def category_without_model(connection: AsyncConnection, entry: Entry) -> str | None:
    """Steps 1 to 3: taught words, the owner's own categories, then the lists. Income always
    gets one; None for spending none of them places."""
    for step in (remembered_category, own_category_in):
        found = await step(connection, entry.owner, entry.name, entry.direction)
        if found is not None:
            return found
    if entry.direction is EntryDirection.INCOME:
        return read_category(entry.name, Direction.INCOME)
    return starter_category(entry.name)


async def choose_category(
    connection: AsyncConnection, recorder: Recorder, entry: Entry, categorising: Categorising
) -> Chosen:
    placed = await category_without_model(connection, entry)
    if placed is not None:
        return Chosen(placed)
    choices = await choices_for(connection, entry.owner, EntryDirection.SPENDING)
    shared = await shared_category(connection, keys_of(entry.name))
    if shared in choices:
        return Chosen(shared)  # D81: saves a model call
    if categorising.categoriser is None:
        return Chosen(DEFAULT_SPENDING_CATEGORY)
    guess = await _guess(connection, recorder, Guessing(entry.name, choices), categorising)
    return Chosen(DEFAULT_SPENDING_CATEGORY) if guess is None else Chosen(guess, is_guess=True)


@dataclass(frozen=True)
class Guessing:
    """What the model is asked: the entry's name, and the categories it may answer with
    (the built-ins and the owner's own, D60)."""

    name: str
    choices: tuple[str, ...]


async def _guess(
    connection: AsyncConnection, recorder: Recorder, guessing: Guessing, categorising: Categorising
) -> str | None:
    """The model's category, or None if it failed, timed out, the cap is reached or the
    person has spent their share of today (D65: entries count toward it too), or, on
    Gratis once plans start, Gratis has spent its half of today (D129).

    A missing guess never stops the draft: the entry goes in Lainnya, and the person
    can change it. A failed call is still recorded, so the dashboard counts it.
    """
    assert categorising.categoriser is not None  # checked by the caller
    now = datetime.now(UTC)
    try:
        await ensure_budget(connection, categorising.monthly_budget_usd, now)
        await ensure_fair_share(connection, categorising.monthly_budget_usd, recorder.user_id, now)
        budget_usd, starts_on = categorising.monthly_budget_usd, categorising.plans_start_on
        await ensure_gratis_share_for(connection, recorder, budget_usd, starts_on)
    except RefusedError:
        return None
    try:
        with recorder.step(StepKind.CATEGORISE) as usage:
            guess = await categorising.categoriser.guess(guessing.name, guessing.choices)
            usage.append(guess.usage)
    except StepFailedError:
        return None
    await add_spend(connection, datetime.now(UTC), recorder.steps[-1].estimated_cost_microusd)
    return guess.category
