"""The words an owner taught Yosan, for that owner only (D31, D123).

Two ways to teach, kept apart in `category_words.taught_by`:

- a correction: the person changed a draft's category, or ticked "Ingat untuk …" on a
  saved entry. The whole name and each of its words take the new category at once, and
  replace anything learned before.
- a kept guess: the model chose the category and the person saved the draft as it was.
  The whole name is learned at once. A single word of a longer name only once two
  different names agree, so keeping "kado mama" under Lainnya never teaches "mama".
  Lainnya and Pemasukan Lain are never learned from a guess, and a guess never replaces
  a correction.

Looking up, corrections come before kept guesses, and in each the whole name before its
words. Only corrections count toward the words everyone shares (shared_words.py, D81).
Deleting a person or business deletes all of it (deletion/rows.py).
"""

import re
from datetime import UTC, datetime
from typing import Final

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.content.tables import category_words
from ava.entries.custom_categories import choices_for
from ava.metadata.records import Owner
from ava.metadata.vocabulary import EntryDirection, TaughtBy
from ava.parsing.keywords import (
    DEFAULT_SPENDING_CATEGORY,
    MEASURE_WORDS,
    NUMBER_WORDS,
    OTHER_INCOME_CATEGORY,
)
from ava.parsing.name_matching import fold_name

MIN_LATIN_WORD_LENGTH = 3  # "di", "ke" and the like say nothing about a category
MAX_WORDS = 5  # an entry's name is short; a long one is remembered by its first words
MAX_WORD_LENGTH = 40  # the column's size; a longer whole name isn't kept
# Runs of plain letters, or of Japanese ones (々, kana and kanji): Japanese has no spaces,
# so "コンビニ弁当" is one word.
WORD_PATTERN: Final = re.compile("[a-z]+|[\u3005\u3041-\u30ff\u3400-\u9fff\uf900-\ufaff]+")
LATIN_WORD: Final = re.compile(r"[a-z]+")
IGNORED_WORDS: Final = (
    MEASURE_WORDS | NUMBER_WORDS | frozenset("bayar beli dan untuk buat yang".split())
)
CATCH_ALLS: Final = frozenset((DEFAULT_SPENDING_CATEGORY, OTHER_INCOME_CATEGORY))


def _says_something(word: str) -> bool:
    if word in IGNORED_WORDS:
        return False
    return LATIN_WORD.fullmatch(word) is None or len(word) >= MIN_LATIN_WORD_LENGTH


def words_of(name: str) -> list[str]:
    """The words of an entry's name that could say what it is, folded, in order, once each."""
    words: list[str] = []
    for word in WORD_PATTERN.findall(fold_name(name)):
        if _says_something(word) and word[:MAX_WORD_LENGTH] not in words:
            words.append(word[:MAX_WORD_LENGTH])
    return words[:MAX_WORDS]


def whole_name_of(name: str) -> str | None:
    """The folded name as one key; None when it is empty or too long for the column."""
    folded = fold_name(name)
    return folded if 0 < len(folded) <= MAX_WORD_LENGTH else None


def keys_of(name: str) -> list[str]:
    """What a name is looked up by: the whole name first, then its words."""
    whole = whole_name_of(name)
    words = words_of(name)
    if whole is None:
        return words
    return [whole, *(word for word in words if word != whole)]


async def remembered_category(
    connection: AsyncConnection, owner: Owner, name: str, direction: EntryDirection
) -> str | None:
    """The category the owner taught for this name, if it fits the direction: corrections
    first, then kept guesses; in each the whole name, then the words in order."""
    keys = keys_of(name)
    if not keys:
        return None
    rows = await connection.execute(
        select(category_words.c.word, category_words.c.taught_by, category_words.c.category).where(
            category_words.c.owner_kind == owner.kind,
            category_words.c.owner_id == owner.owner_id,
            category_words.c.word.in_(keys),
        )
    )
    taught = {(word, TaughtBy(by)): category for word, by, category in rows.all()}
    choices = await choices_for(connection, owner, direction)
    for by in (TaughtBy.CORRECTION, TaughtBy.GUESS):
        for key in keys:
            category = taught.get((key, by))
            if category in choices:
                return category
    return None


async def _keep(
    connection: AsyncConnection, owner: Owner, word: str, category: str, by: TaughtBy
) -> None:
    """Files one word under the category; a guess never replaces a correction."""
    now = datetime.now(UTC)
    statement = insert(category_words).values(
        owner_kind=owner.kind,
        owner_id=owner.owner_id,
        word=word,
        category=category,
        taught_by=by,
        updated_at=now,
    )
    replaces = None if by is TaughtBy.CORRECTION else category_words.c.taught_by == TaughtBy.GUESS
    await connection.execute(
        statement.on_conflict_do_update(
            index_elements=["owner_kind", "owner_id", "word"],
            set_={"category": category, "taught_by": by, "updated_at": now},
            where=replaces,
        )
    )


async def remember_category(
    connection: AsyncConnection, owner: Owner, name: str, category: str
) -> None:
    """A correction: the whole name and each of its words now mean this category."""
    for key in keys_of(name):
        await _keep(connection, owner, key, category, TaughtBy.CORRECTION)


async def _another_name_agrees(
    connection: AsyncConnection, owner: Owner, word: str, category: str, whole: str
) -> bool:
    """True when a different kept guess with this word went in the same category."""
    rows = await connection.execute(
        select(category_words.c.word).where(
            category_words.c.owner_kind == owner.kind,
            category_words.c.owner_id == owner.owner_id,
            category_words.c.taught_by == TaughtBy.GUESS,
            category_words.c.category == category,
            category_words.c.word.contains(word, autoescape=True),
            category_words.c.word.not_in((whole, word)),
        )
    )
    return any(word in words_of(other) for other in rows.scalars())


async def learn_kept_guess(
    connection: AsyncConnection, owner: Owner, name: str, category: str
) -> None:
    """The person saved the model's guess as it was: learn the name, and any of its words
    another kept name agrees on."""
    whole = whole_name_of(name)
    if whole is None or category in CATCH_ALLS:
        return
    await _keep(connection, owner, whole, category, TaughtBy.GUESS)
    for word in words_of(name):
        if word != whole and await _another_name_agrees(connection, owner, word, category, whole):
            await _keep(connection, owner, word, category, TaughtBy.GUESS)
