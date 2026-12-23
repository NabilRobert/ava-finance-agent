"""Reporting a sign-in code nobody asked for (D97).

Each code email carries a "Report it" link with a one-time token. The token is random and
is never the code: a code in a link would be a magic link (D86), and it would sit in the
browser's history. Only the inbox's owner has the email, so only they can pause their own
address. Using the token pauses the address's codes for a day and ends its live code; the
web back end then tells the admin.

Like the codes (`email_codes.py`), the token is kept only as a keyed hash, beside the
keyed hash of the address, so a copy of the database names nobody and holds no token that
works. A token works once and only while recent: using it deletes it. A used, expired or
made-up token changes nothing, and the caller answers it like a real one.
"""

import hashlib
import hmac
import secrets
from datetime import datetime, timedelta

from sqlalchemy import delete, func
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.content.account_tables import email_code_reports, email_codes
from ava.signin.email_codes import address_hash_of

REPORT_TOKEN_BYTES = 32  # 256 random bits: guessing one is hopeless
# A stray code email may be read days later; a week covers that and then the token ends.
REPORT_TOKEN_LIFETIME = timedelta(days=7)
REPORT_PAUSE = timedelta(hours=24)  # "we've paused codes to this address for a day"
MAX_REPORT_TOKEN_LENGTH = 64  # token_urlsafe(32) is 43 characters; anything longer is made up
REPORT_KEY_CONTEXT = b"report\n"  # so a token's hash can never equal a code's


def _token_hash(key: bytes, token: str) -> str:
    return hmac.new(key, REPORT_KEY_CONTEXT + token.encode(), hashlib.sha256).hexdigest()


async def save_report_token(
    connection: AsyncConnection, key: bytes, inbox: str, now: datetime
) -> str:
    """A new one-time report token for an email to `inbox` (its `email_key`); only its hash
    is kept."""
    token = secrets.token_urlsafe(REPORT_TOKEN_BYTES)
    await connection.execute(
        insert(email_code_reports).values(
            token_hash=_token_hash(key, token),
            address_hash=address_hash_of(key, inbox),
            expires_at=now + REPORT_TOKEN_LIFETIME,
        )
    )
    return token


async def report_code(
    connection: AsyncConnection, key: bytes, token: str, now: datetime
) -> datetime | None:
    """Uses `token`: its inbox's codes pause until the returned moment, and its live code
    ends. None when the token did nothing: used already, expired, or never made."""
    used = await connection.execute(
        delete(email_code_reports)
        .where(
            email_code_reports.c.token_hash == _token_hash(key, token),
            email_code_reports.c.expires_at > now,
        )
        .returning(email_code_reports.c.address_hash)
    )
    address_hash = used.scalar_one_or_none()
    if address_hash is None:
        return None
    paused_until = now + REPORT_PAUSE
    await _pause(connection, address_hash, paused_until, now)
    return paused_until


async def _pause(
    connection: AsyncConnection, address_hash: str, paused_until: datetime, now: datetime
) -> None:
    """Pauses the inbox's codes and ends its live code. Its row may be gone already (the
    clean-up removes it once the code and its window end), so a paused, empty one is made."""
    paused_row = {
        "address_hash": address_hash,
        "code_hash": "",  # matches no code
        "expires_at": now,
        "tries_left": 0,
        "window_started_at": now,
        "sent_in_window": 0,
        "paused_until": paused_until,
    }
    await connection.execute(
        insert(email_codes)
        .values(**paused_row)
        .on_conflict_do_update(
            index_elements=["address_hash"],
            set_={
                "paused_until": paused_until,
                "expires_at": func.least(email_codes.c.expires_at, now),
            },
        )
    )


async def forget_old_report_tokens(connection: AsyncConnection, now: datetime) -> int:
    """Tokens past their week, used or not: the daily clean-up's share of reports."""
    ended = await connection.execute(
        delete(email_code_reports).where(email_code_reports.c.expires_at <= now)
    )
    return ended.rowcount
