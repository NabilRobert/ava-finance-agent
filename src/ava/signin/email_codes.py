"""The 6-digit codes mailed for email sign-in and sign-up (D74).

A code works for 5 minutes, once, and 5 wrong tries end it; a new code replaces the old.
At most 3 codes go to one inbox in 15 minutes, which stops someone flooding a stranger's
inbox and keeps the sender's daily limit. The row is keyed by the inbox (`email_key`), so
`Rina@Gmail.com` and `r.ina@gmail.com` share one code and one limit.

Both the address and the code are kept as keyed hashes (HMAC with a key derived from the
master key): someone holding a copy of the database can neither read who asked for a code
nor try the million codes against it. A spent code's row stays until its window ends, so
signing in doesn't reset the 3-in-15-minutes limit; the daily clean-up removes old rows.

A report of a code nobody asked for pauses the inbox for a day (`code_reports.py`, D97).
A paused inbox still gets a code row and is counted like any other, so asking for a code
answers the same, in the same time; the caller just doesn't send it.
"""

import hashlib
import hmac
from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy import delete, func, or_, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.content.account_tables import email_codes
from ava.crypto import derived_key
from ava.signin.web_signin import WrongCode, random_code

EMAIL_CODE_LIFETIME = timedelta(minutes=5)
EMAIL_CODE_DIGITS = 6
EMAIL_CODE_TRIES = 5
CODES_PER_WINDOW = 3
CODE_WINDOW = timedelta(minutes=15)
CODE_KEY_CONTEXT = b"ava email codes"


@dataclass(frozen=True)
class TooManyCodes:
    minutes_left: int  # until the inbox may get another code


@dataclass(frozen=True)
class ReplacedCode:
    """What a new code overwrote, kept so a refused send can put it back (bug 67). Putting
    back a code that no longer worked (spent, expired, or the empty first row) leaves it
    not working, so it needs no special case."""

    code_hash: str
    expires_at: datetime
    tries_left: int


@dataclass(frozen=True)
class CodeWindow:
    """An inbox's `email_codes` row: its current code, and how many were sent in its window."""

    code_hash: str  # empty on a first request's row, so it matches no code
    expires_at: datetime
    tries_left: int
    window_started_at: datetime  # the 15 minutes that CODES_PER_WINDOW counts within
    sent_in_window: int
    paused_until: datetime | None  # None while no report has paused the inbox (D97)


@dataclass(frozen=True)
class IssuedCode:
    """A new code, and whether its inbox is paused, when it must not be sent (D97)."""

    code: str  # to put in the email; only its keyed hash is stored
    replaced: ReplacedCode
    is_paused: bool = False


def email_code_key(master_key: bytes) -> bytes:
    """The codes' own key, so the master key itself never hashes anything people type."""
    return derived_key(master_key, CODE_KEY_CONTEXT)


def address_hash_of(key: bytes, inbox: str) -> str:
    """The inbox as `email_codes` and `email_code_reports` key it: a keyed hash, not the address."""
    return hmac.new(key, inbox.encode(), hashlib.sha256).hexdigest()


def _code_hash(key: bytes, address_hash: str, code: str) -> str:
    return hmac.new(key, f"{address_hash}\n{code}".encode(), hashlib.sha256).hexdigest()


def _minutes_until(moment: datetime, now: datetime) -> int:
    return max(1, -(-int((moment - now).total_seconds()) // 60))  # rounded up


async def _locked_row(connection: AsyncConnection, address_hash: str, now: datetime) -> CodeWindow:
    """The inbox's row, locked until the transaction ends. A first request makes it, empty
    (no live code, nothing sent yet): with no row, FOR UPDATE locks nothing, and requests
    arriving together would each start their own window and all be sent (bug 68)."""
    empty = {
        "code_hash": "",  # matches no code
        "expires_at": now,
        "tries_left": 0,
        "window_started_at": now,
        "sent_in_window": 0,
    }
    await connection.execute(
        insert(email_codes)
        .values(address_hash=address_hash, **empty)
        .on_conflict_do_nothing(index_elements=["address_hash"])
    )
    row = (
        await connection.execute(
            select(email_codes).where(email_codes.c.address_hash == address_hash).with_for_update()
        )
    ).one()
    return CodeWindow(
        row.code_hash,
        row.expires_at,
        row.tries_left,
        row.window_started_at,
        row.sent_in_window,
        row.paused_until,
    )


async def issue_email_code(
    connection: AsyncConnection, key: bytes, inbox: str, now: datetime
) -> IssuedCode | TooManyCodes:
    """A fresh code for `inbox` (its `email_key`), or how long until it may have one. A
    paused inbox gets one all the same (`is_paused`), so its answer is like any other's."""
    address_hash = address_hash_of(key, inbox)
    window = await _locked_row(connection, address_hash, now)
    if now >= window.window_started_at + CODE_WINDOW:
        window_started_at, sent_in_window = now, 1
    elif window.sent_in_window >= CODES_PER_WINDOW:
        return TooManyCodes(_minutes_until(window.window_started_at + CODE_WINDOW, now))
    else:
        window_started_at, sent_in_window = window.window_started_at, window.sent_in_window + 1
    code = random_code(EMAIL_CODE_DIGITS)
    values = {
        "code_hash": _code_hash(key, address_hash, code),
        "expires_at": now + EMAIL_CODE_LIFETIME,
        "tries_left": EMAIL_CODE_TRIES,
        "window_started_at": window_started_at,
        "sent_in_window": sent_in_window,
    }
    await connection.execute(
        update(email_codes).where(email_codes.c.address_hash == address_hash).values(**values)
    )
    replaced = ReplacedCode(window.code_hash, window.expires_at, window.tries_left)
    is_paused = window.paused_until is not None and window.paused_until > now
    return IssuedCode(code, replaced, is_paused)


async def withdraw_email_code(
    connection: AsyncConnection, key: bytes, inbox: str, issued: IssuedCode
) -> bool:
    """Takes back a code whose email was refused (D86). The inbox's window always counts one
    code fewer, since a refused email used none of its codes, even when a newer request has
    replaced the code meanwhile (bug 69: refusals that overlapped kept their counts and
    locked the inbox out). The code itself is undone only if it is still the current one:
    it stops working and the code it replaced works again (bug 67: that email may still
    arrive). Accepted: when two refused sends overlap, the later one can bring back the
    earlier refused code, which nobody received, rather than the one in the inbox; the
    person asks again. Preventing it would mean holding a lock across the send. True if
    the code was undone."""
    address_hash = address_hash_of(key, inbox)
    replaced = issued.replaced
    this_inbox = email_codes.c.address_hash == address_hash
    undone = await connection.execute(
        update(email_codes)
        .where(this_inbox, email_codes.c.code_hash == _code_hash(key, address_hash, issued.code))
        .values(
            code_hash=replaced.code_hash,
            expires_at=replaced.expires_at,
            tries_left=replaced.tries_left,
        )
    )
    await connection.execute(
        update(email_codes)
        .where(this_inbox)
        .values(sent_in_window=func.greatest(email_codes.c.sent_in_window - 1, 0))
    )
    return undone.rowcount == 1


async def spend_email_code(
    connection: AsyncConnection, key: bytes, inbox: str, code: str, now: datetime
) -> bool | WrongCode:
    """True for the right code (it stops working), a wrong code's tries left, or False when
    the inbox has no live code (none asked for, spent, expired or out of tries)."""
    address_hash = address_hash_of(key, inbox)
    live = email_codes.c.address_hash == address_hash
    stored = await connection.scalar(
        select(email_codes.c.code_hash)
        .where(live, email_codes.c.expires_at > now, email_codes.c.tries_left > 0)
        .with_for_update()
    )
    if stored is None:
        return False
    if hmac.compare_digest(stored, _code_hash(key, address_hash, code)):
        await connection.execute(update(email_codes).where(live).values(expires_at=now))
        return True
    tries_left = await connection.scalar(
        update(email_codes)
        .where(live)
        .values(tries_left=email_codes.c.tries_left - 1)
        .returning(email_codes.c.tries_left)
    )
    return WrongCode(int(tries_left)) if tries_left else False


async def forget_old_codes(connection: AsyncConnection, now: datetime) -> int:
    """Rows whose code, window and any pause have all ended: nothing of the address is left."""
    ended = await connection.execute(
        delete(email_codes).where(
            email_codes.c.expires_at <= now,
            email_codes.c.window_started_at + CODE_WINDOW <= now,
            or_(email_codes.c.paused_until.is_(None), email_codes.c.paused_until <= now),
        )
    )
    return ended.rowcount
