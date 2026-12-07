"""The purge job: nothing is kept longer than it's needed (D38, rule 7, after the tracker's
`tracker/ledger/retention.py` on main).

`ava purge` runs this daily with the owner's login, beside `ava purge-deletions`. Entries,
receipts and taught words stay until their owner deletes them; what goes is what only
mattered for a while:

- a draft nobody saved or turned down within a week;
- an idempotency key a month old, long past any retry of its request;
- a sign-in link or an invite link past its expiry, and a cached answer past its hour;
- an Ask message older than 90 days (D37, `chat.py: forget_old_messages`).

It also closes, as failed, a request still `running` an hour after it started: a question
whose caller left before its answer began, or whose stream broke on a database error,
never wrote its final row.
"""

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Final

from sqlalchemy import delete, update
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine

from ava.chat import forget_old_messages
from ava.content.cache_tables import answer_cache
from ava.content.tables import business_invites, entry_drafts, idempotency_keys, web_signin_tokens
from ava.metadata.tables import requests
from ava.metadata.vocabulary import RequestStatus

DRAFT_RETENTION: Final = timedelta(days=7)  # its buttons in Telegram then say it's gone
IDEMPOTENCY_RETENTION: Final = timedelta(days=30)  # the tracker kept bare message ids as long
# An answer has 30 s (ask.py: ANSWER_DEADLINE_SECONDS); a request running an hour is abandoned.
STALE_REQUEST_AGE: Final = timedelta(hours=1)


@dataclass(frozen=True)
class PurgeResult:
    drafts: int
    idempotency_keys: int
    signin_links: int
    invites: int
    cached_answers: int
    chat_messages: int
    stale_requests: int


async def purge_expired(owner_engine: AsyncEngine, now: datetime) -> PurgeResult:
    async with owner_engine.begin() as connection:
        drafts = await connection.execute(
            delete(entry_drafts).where(entry_drafts.c.created_at < now - DRAFT_RETENTION)
        )
        keys = await connection.execute(
            delete(idempotency_keys).where(
                idempotency_keys.c.created_at < now - IDEMPOTENCY_RETENTION
            )
        )
        links = await connection.execute(
            delete(web_signin_tokens).where(web_signin_tokens.c.expires_at <= now)
        )
        invites = await connection.execute(
            delete(business_invites).where(business_invites.c.expires_at <= now)
        )
        answers = await connection.execute(
            delete(answer_cache).where(answer_cache.c.expires_at <= now)
        )
        chat_messages = await forget_old_messages(connection, now)
        stale_requests = await close_stale_requests(connection, now)
    return PurgeResult(
        drafts.rowcount,
        keys.rowcount,
        links.rowcount,
        invites.rowcount,
        answers.rowcount,
        chat_messages,
        stale_requests,
    )


async def close_stale_requests(connection: AsyncConnection, now: datetime) -> int:
    closed = await connection.execute(
        update(requests)
        .where(
            requests.c.status == RequestStatus.RUNNING,
            requests.c.started_at < now - STALE_REQUEST_AGE,
        )
        .values(status=RequestStatus.FAILED, finished_at=now, updated_at=now)
    )
    return closed.rowcount
