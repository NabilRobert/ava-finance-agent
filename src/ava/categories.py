"""Which category an entry goes in (D31), in one order for drafts from a message or the form:

1. words the owner taught Ava by changing a draft's category ("avengers" -> Hiburan);
2. the starter word lists (src/ava/parsing/keywords.py);
3. for spending the lists can't place, a model's guess from the entry's name (categoriser.py);
4. otherwise Lainnya.

The person can always change it on the draft; a change is remembered for next time.
"""

import re
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import TYPE_CHECKING

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.budget import add_spend, ensure_budget
from ava.categoriser import Categoriser
from ava.content.tables import category_words
from ava.gates import RefusedError
from ava.metadata.records import Owner
from ava.metadata.vocabulary import EntryDirection, StepKind
from ava.parsing.keywords import (
    DEFAULT_SPENDING_CATEGORY,
    INCOME_CATEGORIES,
    MEASURE_WORDS,
    NUMBER_WORDS,
    SPENDING_CATEGORIES,
)
from ava.parsing.message import Direction, read_category
from ava.recording import Recorder, StepFailedError

if TYPE_CHECKING:
    from ava.rate_limits import PersonLimits

MIN_WORD_LENGTH = 3  # "di", "ke" and the like say nothing about a category
MAX_WORDS = 5  # an entry's name is short; a long one is remembered by its first words
MAX_WORD_LENGTH = 40  # the column's size
WORD_PATTERN = re.compile(r"[a-z]+")
IGNORED_WORDS = MEASURE_WORDS | NUMBER_WORDS | frozenset("bayar beli dan untuk buat yang".split())


def choices_for(direction: EntryDirection) -> tuple[str, ...]:
    return INCOME_CATEGORIES if direction == EntryDirection.INCOME else SPENDING_CATEGORIES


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
    for word in words:
        if taught.get(word) in choices_for(direction):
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
    spend_cap_usd: float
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
    if rules != DEFAULT_SPENDING_CATEGORY or categorising.categoriser is None:
        return rules
    guess = await _guess(connection, recorder, entry.name, categorising)
    return guess or DEFAULT_SPENDING_CATEGORY


async def _guess(
    connection: AsyncConnection, recorder: Recorder, name: str, categorising: Categorising
) -> str | None:
    """The model's category, or None if it failed, timed out or the cap is reached.

    A missing guess never stops the draft: the entry goes in Lainnya, and the person
    can change it. A failed call is still recorded, so the dashboard counts it.
    """
    assert categorising.categoriser is not None  # checked by the caller
    try:
        await ensure_budget(connection, categorising.spend_cap_usd)
    except RefusedError:
        return None
    try:
        with recorder.step(StepKind.CATEGORISE) as usage:
            guess = await categorising.categoriser.guess(name, SPENDING_CATEGORIES)
            usage.append(guess.usage)
    except StepFailedError:
        return None
    await add_spend(
        connection, datetime.now(UTC).date(), recorder.steps[-1].estimated_cost_microusd
    )
    return guess.category
