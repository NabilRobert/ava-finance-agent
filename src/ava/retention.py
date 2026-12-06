"""The purge job: nothing is kept longer than it's needed (D38, rule 7, after the tracker's
`tracker/ledger/retention.py` on main).

`ava purge` runs this daily with the owner's login, beside `ava purge-deletions`. Entries,
receipts and taught words stay until their owner deletes them; what goes is what only
mattered for a while:

- a draft nobody saved or turned down within a week;
- an idempotency key a month old, long past any retry of its request;
- a sign-in link or an invite link past its expiry, and a cached answer past its hour;
- an Ask message older than 90 days (D37, `chat.py: forget_old_messages`).
"""

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Final

from sqlalchemy import delete
from sqlalchemy.ext.asyncio import AsyncEngine

from ava.chat import forget_old_messages
from ava.content.cache_tables import answer_cache
from ava.content.tables import business_invites, entry_drafts, idempotency_keys, web_signin_tokens

DRAFT_RETENTION: Final = timedelta(days=7)  # its buttons in Telegram then say it's gone
IDEMPOTENCY_RETENTION: Final = timedelta(days=30)  # the tracker kept bare message ids as long


@dataclass(frozen=True)
class PurgeResult:
    drafts: int
    idempotency_keys: int
    signin_links: int
    invites: int
    cached_answers: int
    chat_messages: int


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
    return PurgeResult(
        drafts.rowcount,
        keys.rowcount,
        links.rowcount,
        invites.rowcount,
        answers.rowcount,
        chat_messages,
    )
