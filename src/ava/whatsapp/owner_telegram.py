"""Telling a Telegram owner at once that a WhatsApp joined their account, and its "Not me"
(bug 138d, D118).

A web session alone, perhaps an intruder's, can make a WhatsApp code and send it from any
phone; for someone with Telegram that WhatsApp connects at its "YA". So every connection or
replacement on an account with Telegram is told there, whoever started it: one extra
message for an owner who did it themself is fine.

The notice's "Not me" names the connection by the moment it was made (`connection_mark`),
so an old button never cuts off a WhatsApp connected since, even the same chat again. It
disconnects that WhatsApp, drops any live connect code and ends every web session.
"""

import logging
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Literal

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.content.tables import users
from ava.content.whatsapp_tables import whatsapp_accounts, whatsapp_connect_codes
from ava.offered_languages import handed_out_language
from ava.signin.web_sessions import end_sessions, session_cut_off

log = logging.getLogger(__name__)

EPOCH = datetime(1970, 1, 1, tzinfo=UTC)
MICROSECOND = timedelta(microseconds=1)  # Postgres keeps connected_at to the microsecond

# What the "Not me" did: disconnected the WhatsApp it was about, or found that one gone
# (disconnected or replaced since) and left the WhatsApp connected now alone.
type NotMeOutcome = Literal["disconnected", "already_gone"]


@dataclass(frozen=True)
class OwnerTelegram:
    """Where to tell the owner, and which connection the notice is about."""

    telegram_user_id: int
    language: str | None  # None: the person never chose one, so the default
    connection_mark: int  # connected_at as whole microseconds since 1970


def connection_mark(connected_at: datetime) -> int:
    """A whole number, exact to the microsecond, that fits in a Telegram button."""
    return (connected_at - EPOCH) // MICROSECOND


async def owner_telegram(
    connection: AsyncConnection, user_id: uuid.UUID, connected_at: datetime
) -> OwnerTelegram | None:
    """The owner's Telegram for a WhatsApp connected at `connected_at`; None without one."""
    row = (
        await connection.execute(
            select(users.c.telegram_user_id, handed_out_language()).where(
                users.c.user_id == user_id
            )
        )
    ).one_or_none()
    if row is None or row.telegram_user_id is None:
        return None
    return OwnerTelegram(row.telegram_user_id, row.language, connection_mark(connected_at))


async def disconnect_after_not_me(
    connection: AsyncConnection, user_id: uuid.UUID, mark: int, now: datetime
) -> NotMeOutcome | None:
    """Disconnects the WhatsApp connected at `mark`, drops any live code and ends every web
    session; None when there's no such person.

    Rows are taken in a WhatsApp "YA"'s order (code, person, chat; ava/whatsapp/confirm.py),
    so the two at once wait for each other instead of deadlocking."""
    await connection.execute(
        delete(whatsapp_connect_codes).where(whatsapp_connect_codes.c.user_id == user_id)
    )
    if not await end_sessions(connection, user_id, session_cut_off(now)):
        return None
    removed = await connection.execute(
        delete(whatsapp_accounts).where(
            whatsapp_accounts.c.user_id == user_id,
            whatsapp_accounts.c.connected_at == EPOCH + mark * MICROSECOND,
        )
    )
    outcome: NotMeOutcome = "disconnected" if removed.rowcount else "already_gone"
    log.info("Not me on a WhatsApp notice: %s, sessions ended for %s", outcome, user_id)
    return outcome
