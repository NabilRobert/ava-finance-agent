"""The answer cache: the same question from the same owner, on unchanged data, answered once.

The key (phase 4, "Answer cache") is the context, the answer's language, the owner's today,
the owner's data version and the cleaned-up question, hashed. The language is there because a
short question ("saham?") takes the person's saved language, so the same words can need an
answer in another language once they change it.

The version is raised by a database trigger whenever the owner's entries or attachments change
(migration 0010), so a changed answer never matches an old key and nothing has to remember to
clear the cache. Today's date in the key fixes "today" and "this month" to the day the answer
was given. Holdings and the assets switch raise the same version (migration 0035), and the
newest price fetch is in the key too (A4, phase 4, piece 5), so an answer about worth never
outlives the prices it was worked out with.

One lifetime for every answer: the design allowed 24 hours for questions about closed periods,
but today's date is already in the key, so no answer outlives its day; an hour keeps a missed
version bump small. Only grounded answers are kept. Owner-scoped, and deleted with the owner.
"""

import hashlib
import re
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import NotRequired, TypedDict

from sqlalchemy import ColumnElement, Table, and_, delete, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.content.asset_tables import prices
from ava.content.cache_tables import answer_cache, owner_data_versions
from ava.metadata.records import Owner
from ava.metadata.vocabulary import OwnerKind
from ava.parsing.amount import Currency
from ava.request.owners import home_currency_of

CACHE_LIFETIME = timedelta(hours=1)
NEVER_CHANGED = 0  # an owner with no version row has never had an entry or attachment
NO_PRICES_YET = "no prices"
TRAILING_PUNCTUATION = "?!. "
SPACES = re.compile(r"\s+")


class CachedAnswer(TypedDict):
    """What a cached answer keeps of the `done` event; the request id is new on every hit."""

    answer: str
    citations: list[str]  # the entry ids the answer cites
    photos: list[str]  # the attachment ids of the photos it may show
    is_grounded: bool  # every citation is an entry the answer was given (always, once kept)
    # How many entries the answer's totals cover (tools.py: entries_covered); 0 when it
    # searched none. Missing from answers kept before bug 128.
    entry_count: NotRequired[int]


@dataclass(frozen=True)
class AskedIn:
    """What an answer depends on besides the data and the words: whose ledger, which language."""

    context: str  # personal or business
    language: str  # "en", "id" or "ja"


@dataclass(frozen=True)
class CacheKey:
    owner: Owner
    digest: str


def clean_question(text: str) -> str:
    """ "What did I spend in March?" and "what did i  spend in march" are the same question."""
    return SPACES.sub(" ", text.casefold()).strip(TRAILING_PUNCTUATION)


def _is_owner(table: Table, owner: Owner) -> ColumnElement[bool]:
    return and_(table.c.owner_kind == owner.kind, table.c.owner_id == owner.owner_id)


async def data_version(connection: AsyncConnection, owner: Owner) -> int:
    version = await connection.scalar(
        select(owner_data_versions.c.version).where(_is_owner(owner_data_versions, owner))
    )
    return version if version is not None else NEVER_CHANGED


async def newest_price_fetch(connection: AsyncConnection) -> str:
    """When prices were last fetched, for everyone alike: prices have no owner."""
    newest = await connection.scalar(select(func.max(prices.c.fetched_at)))
    return newest.isoformat() if newest is not None else NO_PRICES_YET


async def _home_currency(connection: AsyncConnection, owner: Owner) -> str:
    """The person's home currency; a business ledger stays rupiah for now (D39)."""
    if owner.kind != OwnerKind.USER:
        return Currency.IDR.value
    return (await home_currency_of(connection, owner.owner_id) or Currency.IDR).value


async def cache_key(
    connection: AsyncConnection, owner: Owner, asked_in: AskedIn, today: date, question: str
) -> CacheKey:
    version = await data_version(connection, owner)
    fetched = await newest_price_fetch(connection)
    parts = (
        asked_in.context,
        asked_in.language,
        # Answers name sums in the home currency: changing it mustn't serve the old one.
        await _home_currency(connection, owner),
        today.isoformat(),
        str(version),
        fetched,
        clean_question(question),
    )
    return CacheKey(owner, hashlib.sha256("\n".join(parts).encode()).hexdigest())


async def find_answer(
    connection: AsyncConnection, key: CacheKey, now: datetime
) -> CachedAnswer | None:
    """The kept answer for this key, unless it has expired."""
    return await connection.scalar(
        select(answer_cache.c.response).where(
            _is_owner(answer_cache, key.owner),
            answer_cache.c.cache_key == key.digest,
            answer_cache.c.expires_at > now,
        )
    )


async def keep_answer(
    connection: AsyncConnection, key: CacheKey, done: CachedAnswer, now: datetime
) -> None:
    """Keeps a grounded answer, and clears the owner's expired ones while it is here."""
    await connection.execute(
        delete(answer_cache).where(
            _is_owner(answer_cache, key.owner), answer_cache.c.expires_at <= now
        )
    )
    response: CachedAnswer = {
        "answer": done["answer"],
        "citations": done["citations"],
        "photos": done["photos"],
        "is_grounded": done["is_grounded"],
        "entry_count": done.get("entry_count", 0),
    }
    statement = insert(answer_cache).values(
        owner_kind=key.owner.kind,
        owner_id=key.owner.owner_id,
        cache_key=key.digest,
        response=response,
        expires_at=now + CACHE_LIFETIME,
    )
    await connection.execute(
        statement.on_conflict_do_update(
            index_elements=[
                answer_cache.c.owner_kind,
                answer_cache.c.owner_id,
                answer_cache.c.cache_key,
            ],
            set_={"response": response, "expires_at": statement.excluded.expires_at},
        )
    )


async def forget_answers(connection: AsyncConnection, owner: Owner) -> None:
    """Deletes every kept answer of the owner (a deletion request)."""
    await connection.execute(delete(answer_cache).where(_is_owner(answer_cache, owner)))


async def forget_owner(connection: AsyncConnection, owner: Owner) -> None:
    """Deletes the owner's answers and their version row (the end of the grace period)."""
    await forget_answers(connection, owner)
    await connection.execute(
        delete(owner_data_versions).where(_is_owner(owner_data_versions, owner))
    )
