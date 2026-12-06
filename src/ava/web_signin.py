"""Sign-in links for the web app, sent by the bot on /web (D30).

Telegram's login button works only on the domain set with @BotFather, never on
localhost. A link sent to the person's own Telegram chat proves the same thing:
only the owner of that Telegram account can read it. Each link works once, for
10 minutes (Arthur, 2026-12-05); a new link replaces any older one.
"""

import secrets
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.businesses import token_hash
from ava.content.tables import users, web_signin_tokens

SIGNIN_LIFETIME = timedelta(minutes=10)
SIGNIN_TOKEN_BYTES = 24  # as invite links: 192 random bits


@dataclass(frozen=True)
class SignedInPerson:
    user_id: uuid.UUID
    telegram_user_id: int
    status: str


async def create_signin_token(
    connection: AsyncConnection, user_id: uuid.UUID, now: datetime
) -> str:
    """A fresh link token for this person; any older link stops working."""
    token = secrets.token_urlsafe(SIGNIN_TOKEN_BYTES)
    values = {"token_hash": token_hash(token), "expires_at": now + SIGNIN_LIFETIME}
    statement = insert(web_signin_tokens).values(user_id=user_id, **values)
    await connection.execute(
        statement.on_conflict_do_update(index_elements=["user_id"], set_=values)
    )
    return token


async def redeem_signin_token(
    connection: AsyncConnection, token: str, now: datetime
) -> SignedInPerson | None:
    """Who the link signs in, or None if it's unknown, used or expired. Using it deletes it."""
    used = await connection.scalar(
        delete(web_signin_tokens)
        .where(
            web_signin_tokens.c.token_hash == token_hash(token),
            web_signin_tokens.c.expires_at > now,
        )
        .returning(web_signin_tokens.c.user_id)
    )
    if used is None:
        return None
    row = (
        await connection.execute(
            select(users.c.telegram_user_id, users.c.approval_status).where(users.c.user_id == used)
        )
    ).one_or_none()
    if row is None or row.telegram_user_id is None:
        return None
    return SignedInPerson(used, int(row.telegram_user_id), str(row.approval_status))


@dataclass(frozen=True)
class LinkPreview:
    display_name: str | None
    username: str | None


async def preview_signin_token(
    connection: AsyncConnection, token: str, now: datetime
) -> LinkPreview | None:
    """Whom an unused, unexpired link would sign in, without using it (D36): the page shows
    "Masuk sebagai …" before the person taps. Only the link's holder can ask, and the link
    only ever goes to that person's own Telegram chat (D30)."""
    row = (
        await connection.execute(
            select(users.c.display_name, users.c.username)
            .join(web_signin_tokens, web_signin_tokens.c.user_id == users.c.user_id)
            .where(
                web_signin_tokens.c.token_hash == token_hash(token),
                web_signin_tokens.c.expires_at > now,
            )
        )
    ).one_or_none()
    return None if row is None else LinkPreview(row.display_name, row.username)
