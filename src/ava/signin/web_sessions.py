"""Ending web sessions from the server: "sign out everywhere" (2.2, amends D22).

The web's session stays a signed, stateless cookie (D22). What's added is one time per
person, `users.sessions_valid_after`. "Sign out everywhere" sets it to now, and a session
that signed in before it stops working. "Not me" on a sign-in notice sets it, so do a
password change and the admin's Block.

The check sits in Ava, so neither front end can forget it: the web back end sends each
call's session as `X-Web-Session: <user_id> <signed_in_at>`, and `refuse_ended_sessions`
answers 401 with `X-Session-Ended` for one that has ended. Only the web sends the header;
the bot's calls carry none and pass.
"""

import uuid
from collections.abc import Awaitable, Callable
from datetime import datetime, timedelta

from fastapi import Request, Response
from fastapi.responses import JSONResponse
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine

from ava.content.tables import users
from ava.metadata.vocabulary import ApprovalStatus

SESSION_HEADER = "X-Web-Session"
ENDED_HEADER = "X-Session-Ended"
SESSION_ENDED = "this session was signed out everywhere: sign in again"
UNAUTHORIZED = 401


def session_cut_off(now: datetime) -> datetime:
    """Sessions are stamped to the second, so a cut-off is the next whole second: every
    session so far is before it, and its second (`session_from`) lets the web start this
    browser's fresh session on the right side of it."""
    return (now + timedelta(seconds=1)).replace(microsecond=0)


async def end_sessions(connection: AsyncConnection, user_id: uuid.UUID, now: datetime) -> bool:
    """Ends every web session this person has; False if there's no such person."""
    changed = await connection.execute(
        update(users).where(users.c.user_id == user_id).values(sessions_valid_after=now)
    )
    return changed.rowcount > 0


def _parse(header: str) -> tuple[uuid.UUID, int] | None:
    user_part, _, time_part = header.partition(" ")
    try:
        return uuid.UUID(user_part), int(time_part)
    except ValueError:
        return None


async def has_ended(engine: AsyncEngine, header: str) -> bool:
    """Whether the session named by the header may no longer be used.

    A session from the same second as the sign-out survives: the cookie keeps whole
    seconds, and a password change signs its own browser in again at once."""
    parsed = _parse(header)
    if parsed is None:
        return True
    user_id, signed_in_at = parsed
    async with engine.connect() as connection:
        row = (
            await connection.execute(
                select(users.c.sessions_valid_after, users.c.approval_status).where(
                    users.c.user_id == user_id
                )
            )
        ).first()
    if row is None:
        return False  # gone: the route answers as for anyone unknown
    if row.approval_status == ApprovalStatus.DECLINED:
        return True  # blocked by the admin
    valid_after = row.sessions_valid_after
    return valid_after is not None and signed_in_at < int(valid_after.timestamp())


def refuse_ended_sessions(
    engine: AsyncEngine,
) -> Callable[[Request, Callable[[Request], Awaitable[Response]]], Awaitable[Response]]:
    """Middleware: a web call from an ended session gets 401 before any route runs."""

    async def check(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        header = request.headers.get(SESSION_HEADER)
        if header is not None and await has_ended(engine, header):
            return JSONResponse(
                {"detail": SESSION_ENDED},
                status_code=UNAUTHORIZED,
                headers={ENDED_HEADER: "1"},
            )
        return await call_next(request)

    return check
