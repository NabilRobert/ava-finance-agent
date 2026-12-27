"""Category words everyone shares (D81), so categorising gets cheaper as Yosan learns.

Each person teaches Yosan words by changing a draft's category (D31, `category_words`).
Only those corrections count here: a model's guess the person kept (D123) is the model's
word, not theirs, and three people keeping one guess would share the model's mistake.
When 3 or more different people filed the same word under the same built-in spending
category ("kopi" -> Makan), that word goes in `shared_category_words`, and anyone's entry
with it gets that category without a model call (categories.py: after the person's own
words and the starter lists, before the model's guess).

Privacy: only words at least 3 people agree on are shared, so one person's private words
(a name, a shop) never reach anyone else. Only built-in categories count: a person's own
categories (D60) are theirs. Only people count, never businesses: a business's words come
from its members, so one person with two businesses would otherwise count as three (bug
65). The table holds no owner, and the daily owner job
(`ava purge`) rebuilds it from scratch, so a deleted person's words drop out at the next
rebuild.
"""

from collections import defaultdict
from datetime import datetime
from typing import Final

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.content.tables import category_words, shared_category_words
from ava.metadata.vocabulary import OwnerKind, TaughtBy
from ava.parsing.keywords import DEFAULT_SPENDING_CATEGORY, SPENDING_CATEGORIES

MIN_PEOPLE: Final = 3  # fewer could single out one person's words
SHAREABLE_CATEGORIES: Final = tuple(
    category for category in SPENDING_CATEGORIES if category != DEFAULT_SPENDING_CATEGORY
)


async def _agreement(connection: AsyncConnection) -> dict[str, list[tuple[str, int]]]:
    """For each word, each built-in category and how many different people filed it there."""
    people = func.count(func.distinct(category_words.c.owner_id))
    rows = await connection.execute(
        select(category_words.c.word, category_words.c.category, people)
        .where(
            category_words.c.owner_kind == OwnerKind.USER,
            category_words.c.taught_by == TaughtBy.CORRECTION,  # never a kept guess (D123)
            category_words.c.category.in_(SHAREABLE_CATEGORIES),
        )
        .group_by(category_words.c.word, category_words.c.category)
        .having(people >= MIN_PEOPLE)
    )
    by_word: dict[str, list[tuple[str, int]]] = defaultdict(list)
    for word, category, count in rows.all():
        by_word[word].append((category, count))
    return by_word


def _winner(votes: list[tuple[str, int]]) -> tuple[str, int] | None:
    """The category most people chose; none on a tie, when the word is genuinely unclear."""
    ranked = sorted(votes, key=lambda vote: vote[1], reverse=True)
    if len(ranked) > 1 and ranked[0][1] == ranked[1][1]:
        return None
    return ranked[0]


async def rebuild_shared_words(connection: AsyncConnection, now: datetime) -> int:
    """Replaces the shared words with today's agreement (owner login: it reads everyone's
    words). Returns how many words are shared."""
    await connection.execute(delete(shared_category_words))
    rows: list[dict[str, object]] = []
    for word, votes in (await _agreement(connection)).items():
        winner = _winner(votes)
        if winner is not None:
            rows.append({"word": word, "category": winner[0], "people": winner[1], "built_at": now})
    if rows:
        await connection.execute(shared_category_words.insert(), rows)
    return len(rows)


async def shared_category(connection: AsyncConnection, words: list[str]) -> str | None:
    """The shared category of the first of these words that has one."""
    if not words:
        return None
    rows = await connection.execute(
        select(shared_category_words.c.word, shared_category_words.c.category).where(
            shared_category_words.c.word.in_(words)
        )
    )
    shared = dict(rows.all())
    for word in words:
        if word in shared:
            return shared[word]
    return None
