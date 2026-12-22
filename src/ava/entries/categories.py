"""Which category an entry goes in (D31), in one order for drafts from a message or the form:

1. words the owner taught Ava by changing a draft's category ("avengers" -> Hiburan);
2. the starter word lists (src/ava/parsing/keywords.py);
3. for spending the lists can't place, words 3 or more people agree on (shared_words.py, D81);
4. then a model's guess from the entry's name (categoriser.py), choosing from the built-ins
   and the owner's own categories (D60);
5. otherwise Lainnya.

The person can always change it on the draft; a change is remembered for next time.
"""

import re
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import TYPE_CHECKING

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.content.tables import category_words
from ava.entries.categoriser import Categoriser
from ava.entries.custom_categories import choices_for
from ava.entries.shared_words import shared_category
from ava.limits.budget import add_spend, ensure_budget, ensure_fair_share
from ava.metadata.records import Owner
from ava.metadata.vocabulary import EntryDirection, StepKind
from ava.parsing.keywords import (
    DEFAULT_SPENDING_CATEGORY,
    MEASURE_WORDS,
    NUMBER_WORDS,
)
from ava.parsing.message import Direction, read_category
from ava.request.gates import RefusedError
from ava.request.recording import Recorder, StepFailedError

if TYPE_CHECKING:
    from ava.limits.rate_limits import PersonLimits

MIN_WORD_LENGTH = 3  # "di", "ke" and the like say nothing about a category
MAX_WORDS = 5  # an entry's name is short; a long one is remembered by its first words
MAX_WORD_LENGTH = 40  # the column's size
WORD_PATTERN = re.compile(r"[a-z]+")
IGNORED_WORDS = MEASURE_WORDS | NUMBER_WORDS | frozenset("bayar beli dan untuk buat yang".split())


def words_of(name: str) -> list[str]:
    """The words of an entry's name that could say what it is, in order, without repeats."""
    words: list[str] = []
    for word in WORD_PATTERN.findall(name.lower()):
        if len(word) >= MIN_WORD_LENGTH and word not in IGNORED_WORDS and word not in words:
            words.append(word[:MAX_WORD_LENGTH])
    return words[:MAX_WORDS]


async def remembered_category(
    connection: AsyncConnection, owner: Owner, words: list[str], direction: EntryDirection
) -> str | None:
    """The category of the first remembered word that fits this direction."""
    if not words:
        return None
    rows = await connection.execute(
        select(category_words.c.word, category_words.c.category).where(
            category_words.c.owner_kind == owner.kind,
            category_words.c.owner_id == owner.owner_id,
            category_words.c.word.in_(words),
        )
    )
    taught = {word: category for word, category in rows.all()}
    choices = await choices_for(connection, owner, direction)
    for word in words:
        if taught.get(word) in choices:
            return taught[word]
    return None


async def remember_category(
    connection: AsyncConnection, owner: Owner, name: str, category: str
) -> None:
    """Each word of the name now means this category, for this owner only."""
    now = datetime.now(UTC)
    for word in words_of(name):
        statement = insert(category_words).values(
            owner_kind=owner.kind,
            owner_id=owner.owner_id,
            word=word,
            category=category,
            updated_at=now,
        )
        await connection.execute(
            statement.on_conflict_do_update(
                index_elements=["owner_kind", "owner_id", "word"],
                set_={"category": category, "updated_at": now},
            )
        )


@dataclass(frozen=True)
class Categorising:
    """What choosing a category needs beyond the entry: the model, if any, and the cap."""

    categoriser: Categoriser | None
    monthly_budget_usd: float
    # The person's entry limit (D38, rule 12), counted when a draft is made; None in tests.
    limits: "PersonLimits | None" = None


@dataclass(frozen=True)
class Entry:
    owner: Owner
    name: str
    direction: EntryDirection


async def choose_category(
    connection: AsyncConnection, recorder: Recorder, entry: Entry, categorising: Categorising
) -> str:
    words = words_of(entry.name)
    remembered = await remembered_category(connection, entry.owner, words, entry.direction)
    if remembered is not None:
        return remembered
    rules = read_category(words, Direction(entry.direction.value))
    if rules != DEFAULT_SPENDING_CATEGORY:
        return rules
    choices = await choices_for(connection, entry.owner, EntryDirection.SPENDING)
    shared = await shared_category(connection, words)
    if shared in choices:
        return shared  # D81: saves a model call
    if categorising.categoriser is None:
        return rules
    guess = await _guess(connection, recorder, Guessing(entry.name, choices), categorising)
    return guess or DEFAULT_SPENDING_CATEGORY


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
    person has spent their share of today (D65: entries count toward it too).

    A missing guess never stops the draft: the entry goes in Lainnya, and the person
    can change it. A failed call is still recorded, so the dashboard counts it.
    """
    assert categorising.categoriser is not None  # checked by the caller
    now = datetime.now(UTC)
    try:
        await ensure_budget(connection, categorising.monthly_budget_usd, now)
        await ensure_fair_share(connection, categorising.monthly_budget_usd, recorder.user_id, now)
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
