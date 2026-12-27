"""Sign-in links for the web app, sent on /web in Telegram (D30, amended in 2.2) and on
"web" in WhatsApp (D118).

A link sent to the person's own chat proves they own that account. Since 2.2 the link
has two halves: the token after `#signin=` and a 6-digit code shown under the link in
the chat. The page needs both. A link that leaks on its own (from history, an app that
opened it, a screenshot of the address bar) signs nobody in. The code is checked only
together with its link's token, so it can't be guessed against everyone's codes, and 5
wrong codes kill the link. Each link works once, for 5 minutes; a new link replaces any
older one.
"""

import hashlib
import hmac
import secrets
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy import ColumnElement, and_, delete, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.content.tables import users, web_signin_tokens
from ava.people.businesses import token_hash

SIGNIN_LIFETIME = timedelta(minutes=5)
SIGNIN_TOKEN_BYTES = 24  # as invite links: 192 random bits
SIGNIN_CODE_DIGITS = 6
SIGNIN_CODE_TRIES = 5


@dataclass(frozen=True)
class SignedInPerson:
    user_id: uuid.UUID
    telegram_user_id: int | None
    status: str
    # The second to stamp the new web session with: now, or the account's "signed out
    # before" cut-off when that is later (a password change ends sessions up to the next
    # whole second), so a sign-in right after the change isn't ended at once.
    session_from: int


@dataclass(frozen=True)
class NewLink:
    token: str
    code: str


@dataclass(frozen=True)
class WrongCode:
    tries_left: int


def random_code(digits: int) -> str:
    """A code of `digits` decimal digits, leading zeros kept."""
    return f"{secrets.randbelow(10**digits):0{digits}d}"


def _code_hash(token: str, code: str) -> str:
    """The code tied to its own link: without the 192-bit token, the hash can't be tried."""
    return hashlib.sha256(f"{token}\n{code}".encode()).hexdigest()


async def create_signin_token(
    connection: AsyncConnection, user_id: uuid.UUID, now: datetime
) -> NewLink:
    """A fresh link and its code for this person; any older link stops working."""
    token = secrets.token_urlsafe(SIGNIN_TOKEN_BYTES)
    code = random_code(SIGNIN_CODE_DIGITS)
    values = {
        "token_hash": token_hash(token),
        "expires_at": now + SIGNIN_LIFETIME,
        "code_hash": _code_hash(token, code),
        "tries_left": SIGNIN_CODE_TRIES,
    }
    statement = insert(web_signin_tokens).values(user_id=user_id, **values)
    await connection.execute(
        statement.on_conflict_do_update(index_elements=["user_id"], set_=values)
    )
    return NewLink(token, code)


def _live_link(token: str, now: datetime) -> ColumnElement[bool]:
    return and_(
        web_signin_tokens.c.token_hash == token_hash(token),
        web_signin_tokens.c.expires_at > now,
    )


async def redeem_signin_token(
    connection: AsyncConnection, token: str, code: str, now: datetime
) -> SignedInPerson | WrongCode | None:
    """Who the link and code sign in, a wrong code's tries left, or None if the link is
    unknown, used, expired or out of tries. The right code deletes the link."""
    stored = (
        await connection.execute(
            select(web_signin_tokens.c.user_id, web_signin_tokens.c.code_hash)
            .where(_live_link(token, now))
            .with_for_update()
        )
    ).one_or_none()
    if stored is None:
        return None
    if not hmac.compare_digest(stored.code_hash, _code_hash(token, code)):
        return await _count_wrong_code(connection, stored.user_id)
    await connection.execute(
        delete(web_signin_tokens).where(web_signin_tokens.c.user_id == stored.user_id)
    )
    return await signed_in_person(connection, stored.user_id)


async def _count_wrong_code(connection: AsyncConnection, user_id: uuid.UUID) -> WrongCode | None:
    tries_left = await connection.scalar(
        update(web_signin_tokens)
        .where(web_signin_tokens.c.user_id == user_id)
        .values(tries_left=web_signin_tokens.c.tries_left - 1)
        .returning(web_signin_tokens.c.tries_left)
    )
    if tries_left is None or tries_left <= 0:
        await connection.execute(
            delete(web_signin_tokens).where(web_signin_tokens.c.user_id == user_id)
        )
        return None
    return WrongCode(int(tries_left))


async def signed_in_person(
    connection: AsyncConnection, user_id: uuid.UUID
) -> SignedInPerson | None:
    row = (
        await connection.execute(
            select(
                users.c.telegram_user_id, users.c.approval_status, users.c.sessions_valid_after
            ).where(users.c.user_id == user_id)
        )
    ).one_or_none()
    if row is None:
        return None
    telegram_user_id = None if row.telegram_user_id is None else int(row.telegram_user_id)
    session_from = int(datetime.now(UTC).timestamp())
    if row.sessions_valid_after is not None:
        session_from = max(session_from, int(row.sessions_valid_after.timestamp()))
    return SignedInPerson(user_id, telegram_user_id, str(row.approval_status), session_from)


@dataclass(frozen=True)
class LinkPreview:
    display_name: str | None
    username: str | None
    tries_left: int  # wrong codes the link still takes


async def preview_signin_token(
    connection: AsyncConnection, token: str, now: datetime
) -> LinkPreview | None:
    """Whom an unused, unexpired link would sign in, without using it (D36): the page shows
    "Masuk sebagai …" above the code boxes. Only the link's holder can ask, and the link
    only ever goes to that person's own chat (D30)."""
    row = (
        await connection.execute(
            select(users.c.display_name, users.c.username, web_signin_tokens.c.tries_left)
            .join(web_signin_tokens, web_signin_tokens.c.user_id == users.c.user_id)
            .where(_live_link(token, now))
        )
    ).one_or_none()
    if row is None:
        return None
    return LinkPreview(row.display_name, row.username, int(row.tries_left))
