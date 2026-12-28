"""The purge job: nothing is kept longer than it's needed (D38, rule 7, after the tracker's
`tracker/ledger/retention.py` on main).

`ava purge` runs this daily with the owner's login, beside `ava purge-deletions`. Entries,
receipts and taught words stay until their owner deletes them; what goes is what only
mattered for a while:

- an entry or asset draft nobody saved or turned down within a week (asset drafts: D127);
- an idempotency key a month old, long past any retry of its request;
- a sign-in link or an invite link past its expiry, and a cached answer past its hour;
- an Ask message older than 90 days (D37, `chat.py: forget_old_messages`);
- an email code past its window and a Connect Telegram link past its expiry (D74, D73);
- an email sign-up that never connected Telegram, 7 days on (`unconnected.py`, plan Q13);
- a report or idea marked done, 90 days after it closed (D98, agreement v8).

A payment's proofs go a year after the decision, with their files: that step needs the files
folder, so `run_purge` calls it beside this one (ava/payments/proof_files.py, D133).

It also closes, as failed, a request still `running` an hour after it started: a question
whose caller left before its answer began, or whose stream broke on a database error,
never wrote its final row.
"""

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Final

from sqlalchemy import delete, update
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine

from ava.ask.chat import forget_old_messages
from ava.content.account_tables import chat_connect_codes
from ava.content.asset_tables import holding_drafts
from ava.content.cache_tables import answer_cache
from ava.content.report_tables import reports
from ava.content.tables import business_invites, entry_drafts, idempotency_keys, web_signin_tokens
from ava.deletion.unconnected import forget_unconnected_accounts
from ava.metadata.tables import requests
from ava.metadata.vocabulary import RequestStatus
from ava.reports.vocabulary import DONE_RETENTION
from ava.signin.code_reports import forget_old_report_tokens
from ava.signin.email_codes import forget_old_codes

# For entry and asset drafts alike; a late save then says the draft is gone.
DRAFT_RETENTION: Final = timedelta(days=7)
IDEMPOTENCY_RETENTION: Final = timedelta(days=30)  # the tracker kept bare message ids as long
# An answer has 30 s (ask/answer.py: ANSWER_DEADLINE_SECONDS); a request running an hour is
# abandoned.
STALE_REQUEST_AGE: Final = timedelta(hours=1)


@dataclass(frozen=True)
class SignUpLeftovers:
    email_codes: int
    connect_links: int
    unconnected_accounts: int
    report_tokens: int  # code emails' "Report it" tokens past their week (D97)


@dataclass(frozen=True)
class PurgeResult:
    drafts: int  # entry drafts
    holding_drafts: int
    idempotency_keys: int
    signin_links: int
    invites: int
    cached_answers: int
    chat_messages: int
    stale_requests: int
    sign_ups: SignUpLeftovers
    closed_reports: int


async def forget_sign_up_leftovers(connection: AsyncConnection, now: datetime) -> SignUpLeftovers:
    connect_links = await connection.execute(
        delete(chat_connect_codes).where(chat_connect_codes.c.expires_at <= now)
    )
    return SignUpLeftovers(
        await forget_old_codes(connection, now),
        connect_links.rowcount,
        await forget_unconnected_accounts(connection, now),
        await forget_old_report_tokens(connection, now),
    )


async def purge_expired(owner_engine: AsyncEngine, now: datetime) -> PurgeResult:
    async with owner_engine.begin() as connection:
        drafts = await connection.execute(
            delete(entry_drafts).where(entry_drafts.c.created_at < now - DRAFT_RETENTION)
        )
        asset_drafts = await connection.execute(
            delete(holding_drafts).where(holding_drafts.c.created_at < now - DRAFT_RETENTION)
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
        sign_ups = await forget_sign_up_leftovers(connection, now)
        closed_reports = await forget_closed_reports(connection, now)
    return PurgeResult(
        drafts.rowcount,
        asset_drafts.rowcount,
        keys.rowcount,
        links.rowcount,
        invites.rowcount,
        answers.rowcount,
        chat_messages,
        stale_requests,
        sign_ups,
        closed_reports,
    )


async def forget_closed_reports(connection: AsyncConnection, now: datetime) -> int:
    """Deletes the reports marked done more than DONE_RETENTION ago."""
    forgotten = await connection.execute(
        delete(reports).where(reports.c.closed_at < now - DONE_RETENTION)
    )
    return forgotten.rowcount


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
