"""Asking for a Yosan username in the chats (D144): who is owed the question, and marking it
asked. Only the web makes it a must; the chats ask and never stop recording.

Someone is asked when they are let in, not frozen (nor for not paying: D160), not leaving,
done with the first setup, have accepted v11 (which says a username is required) and have
none. Once, then again when
`username_asked_at` is ASK_AGAIN_AFTER old; setting one anywhere stops it, as it reads the
column. One channel: Telegram if they have it (the bot's loop, bot/username_notices.py),
else WhatsApp, with their next reply. The bell has no username notice: only the web
screen asks there.
"""

import uuid
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Final

from sqlalchemy import Select, exists, or_, select, update
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.agreement import USERNAMES_ASKED_FROM_VERSION
from ava.content.agreement_tables import agreement_acceptances
from ava.content.tables import users
from ava.metadata.vocabulary import ApprovalStatus, OwnerKind
from ava.offered_languages import handed_out_language
from ava.people.username_service import suggested_username
from ava.plans.plan_on import is_frozen_for_not_paying
from ava.request.gates import not_pending

ASK_AGAIN_AFTER: Final = timedelta(days=7)


@dataclass(frozen=True)
class UsernameQuestion:
    suggestion: str  # a free one to offer, worked out now and never saved
    is_reminder: bool  # asked before: the weekly reminder's words, not the first notice's


@dataclass(frozen=True)
class TelegramUsernameNotice:
    user_id: uuid.UUID
    telegram_user_id: int
    language: str | None  # Telegram's language for them; None when it never said
    question: UsernameQuestion


def _owed_query(now: datetime) -> Select[tuple[uuid.UUID]]:
    accepted_v11 = exists().where(
        agreement_acceptances.c.user_id == users.c.user_id,
        agreement_acceptances.c.version >= USERNAMES_ASKED_FROM_VERSION,
    )
    return select(users.c.user_id).where(
        users.c.yosan_username.is_(None),
        users.c.approval_status == ApprovalStatus.APPROVED,
        users.c.frozen_at.is_(None),
        users.c.setup_done_at.is_not(None),
        accepted_v11,
        not_pending(OwnerKind.USER, users.c.user_id),
        or_(
            users.c.username_asked_at.is_(None),
            users.c.username_asked_at <= now - ASK_AGAIN_AFTER,
        ),
    )


async def due_on_telegram(
    connection: AsyncConnection, now: datetime, *, starts_on: date | None
) -> list[TelegramUsernameNotice]:
    """`starts_on` is the plans' start (AVA_PLANS_START_ON); None: plans off."""
    query = (
        _owed_query(now)
        .add_columns(users.c.telegram_user_id, handed_out_language(), users.c.username_asked_at)
        .where(users.c.telegram_user_id.is_not(None))
        .order_by(users.c.created_at)
    )
    owed: list[TelegramUsernameNotice] = []
    for row in await connection.execute(query):
        if await is_frozen_for_not_paying(connection, row.user_id, now, starts_on):
            continue
        question = await _question(connection, row.user_id, row.username_asked_at)
        owed.append(
            TelegramUsernameNotice(row.user_id, int(row.telegram_user_id), row.language, question)
        )
    return owed


async def owed_on_whatsapp(
    connection: AsyncConnection, user_id: uuid.UUID, now: datetime, *, starts_on: date | None
) -> UsernameQuestion | None:
    """The question when this WhatsApp-only person is owed it; None otherwise, and for
    someone with Telegram, whom the bot asks."""
    query = (
        _owed_query(now)
        .add_columns(users.c.username_asked_at)
        .where(users.c.user_id == user_id, users.c.telegram_user_id.is_(None))
    )
    row = (await connection.execute(query)).first()
    if row is None or await is_frozen_for_not_paying(connection, user_id, now, starts_on):
        return None
    return await _question(connection, user_id, row.username_asked_at)


async def _question(
    connection: AsyncConnection, user_id: uuid.UUID, asked_at: datetime | None
) -> UsernameQuestion:
    """`asked_at` None: never asked, so the first notice."""
    suggestion = await suggested_username(connection, user_id)
    return UsernameQuestion(suggestion, is_reminder=asked_at is not None)


async def mark_asked(connection: AsyncConnection, user_id: uuid.UUID, now: datetime) -> None:
    await connection.execute(
        update(users).where(users.c.user_id == user_id).values(username_asked_at=now)
    )
