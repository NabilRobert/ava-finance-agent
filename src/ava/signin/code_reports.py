"""Reporting a sign-in code nobody asked for (D97).

Each code email carries a "Report it" link with a one-time token. The token is random and
is never the code: a code in a link would be a magic link (D86), and it would sit in the
browser's history. Only the inbox's owner has the email, so only they can pause their own
address. Using the token, with the owner's description of what happened, pauses the
address's codes for a day, ends its live code and files a code report in the admin's
reports inbox (D98), where the admin approves it (the pause stays) or rejects it (the pause
lifts) with a reason the owner reads in their Yosan chat. Only an inbox on an account gets
a token, and the token remembers that account: the report is theirs, and its reference
(`reports/reference.py`) is how they and the admin name it.

Like the codes (`email_codes.py`), the token is kept only as a keyed hash, beside the
keyed hash of the address, so a copy of the database names nobody and holds no token that
works. A token works once and only while recent: using it deletes it. A used, expired or
made-up token changes nothing; the page says the link is gone, which tells its holder
nothing about any address, as the token was never typed by anyone. A description
that looks like a card or account number is refused before the token is even looked at, so
the refusal says nothing about the token either. There is no daily count, as other reports
have: each one spends its own email's token, and the codes' window already limits those.
"""

import hashlib
import hmac
import secrets
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy import delete, func, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.content.account_tables import email_code_reports, email_codes
from ava.parsing.sensitive import looks_sensitive
from ava.reports.reference import FiledReport, file_report
from ava.reports.sending import ReportRefusedError
from ava.reports.vocabulary import ReportChannel, ReportKind
from ava.signin.email_codes import address_hash_of

REPORT_TOKEN_BYTES = 32  # 256 random bits: guessing one is hopeless
# A stray code email may be read days later; a week covers that and then the token ends.
REPORT_TOKEN_LIFETIME = timedelta(days=7)
REPORT_PAUSE = timedelta(hours=24)  # "we've paused codes to this address for a day"
MAX_REPORT_TOKEN_LENGTH = 64  # token_urlsafe(32) is 43 characters; anything longer is made up
REPORT_KEY_CONTEXT = b"report\n"  # so a token's hash can never equal a code's


def _token_hash(key: bytes, token: str) -> str:
    return hmac.new(key, REPORT_KEY_CONTEXT + token.encode(), hashlib.sha256).hexdigest()


@dataclass(frozen=True)
class CodeReport:
    """What the report page sends: the token after the link's #, and the owner's words,
    already within the reports' length limit."""

    token: str
    text: str


async def save_report_token(
    connection: AsyncConnection, key: bytes, inbox: str, user_id: uuid.UUID, now: datetime
) -> str:
    """A new one-time report token for an email to `inbox` (its `email_key`), on the account
    `user_id`; only its hash is kept."""
    token = secrets.token_urlsafe(REPORT_TOKEN_BYTES)
    await connection.execute(
        insert(email_code_reports).values(
            token_hash=_token_hash(key, token),
            address_hash=address_hash_of(key, inbox),
            user_id=user_id,
            expires_at=now + REPORT_TOKEN_LIFETIME,
        )
    )
    return token


async def report_code(
    connection: AsyncConnection, key: bytes, report: CodeReport, now: datetime, app_version: str
) -> FiledReport | None:
    """Uses the report's token: its inbox's codes pause for a day, its live code ends, and a
    code report waits in the admin's inbox; returns its id and reference. None when the
    token did nothing:
    used already, expired, or never made. Raises ReportRefusedError for a description that
    looks like a card or account number, whatever the token."""
    if looks_sensitive(report.text):
        raise ReportRefusedError("sensitive_number")
    used = await connection.execute(
        delete(email_code_reports)
        .where(
            email_code_reports.c.token_hash == _token_hash(key, report.token),
            email_code_reports.c.expires_at > now,
        )
        .returning(email_code_reports.c.address_hash, email_code_reports.c.user_id)
    )
    token_row = used.one_or_none()
    if token_row is None:
        return None
    await _pause(connection, token_row.address_hash, now + REPORT_PAUSE, now)
    return await file_report(
        connection,
        {
            "user_id": token_row.user_id,
            "kind": ReportKind.CODE,
            "text": report.text,
            "channel": ReportChannel.EMAIL,
            "address_hash": token_row.address_hash,
            "app_version": app_version,
            "sent_at": now,
        },
    )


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


async def lift_pause(connection: AsyncConnection, address_hash: str, now: datetime) -> None:
    """Ends the inbox's pause now: the admin rejected its report. A pause already over is
    left as it is."""
    await connection.execute(
        update(email_codes)
        .where(email_codes.c.address_hash == address_hash, email_codes.c.paused_until > now)
        .values(paused_until=now)
    )


async def forget_old_report_tokens(connection: AsyncConnection, now: datetime) -> int:
    """Tokens past their week, used or not: the daily clean-up's share of reports."""
    ended = await connection.execute(
        delete(email_code_reports).where(email_code_reports.c.expires_at <= now)
    )
    return ended.rowcount
