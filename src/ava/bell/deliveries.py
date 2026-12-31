"""An announcement's chat messages (D142): what is waiting on Telegram and on WhatsApp, and
marking WhatsApp's told. Telegram's are claimed before sending (telegram_claims.py).

Each person's row is queued once, at publishing (publishing.py), and marked once it went or
can never go, so a restart halfway, or the bot asking again every minute, sends nobody
twice. What is waiting is read again each time: a row of an announcement taken down or
ended, or of someone no longer owed it (frozen, blocked, deleting since), is not sent. One
frozen for not paying (D160) gets what still waits once the account is open again.
"""

import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, datetime
from typing import Final

from sqlalchemy import ColumnElement, Row, and_, func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.agreement.chat_notice import language_of
from ava.bell.announcement_rows import AnnouncementText, texts_from
from ava.bell.owed import is_owed
from ava.bell.vocabulary import (
    AnnouncementKind,
    ChatChannel,
    DeliveryOutcome,
    TextLanguage,
    shown_language,
)
from ava.content.bell_tables import announcement_deliveries, announcements
from ava.content.tables import users
from ava.plans.plan_on import is_frozen_for_not_paying

DUE_PER_REQUEST: Final = 50  # one page for the bot, which sends them one a second


@dataclass(frozen=True)
class ChatAnnouncement:
    """One announcement waiting for one person, in the language they get it in."""

    announcement_id: uuid.UUID
    user_id: uuid.UUID
    telegram_user_id: int | None  # None on WhatsApp
    kind: AnnouncementKind
    language: TextLanguage  # the person's own language, for the chat's own words
    text: AnnouncementText  # by the fallback, when their language wasn't written


@dataclass(frozen=True)
class ToldCounts:
    """How an announcement's chat messages stand, for the admin's page."""

    telegram_sent: int = 0
    telegram_gone: int = 0
    telegram_waiting: int = 0
    whatsapp_sent: int = 0
    whatsapp_waiting: int = 0


def is_live(now: datetime) -> ColumnElement[bool]:
    return and_(
        announcements.c.published_at.is_not(None),
        announcements.c.taken_down_at.is_(None),
        or_(announcements.c.ends_at.is_(None), announcements.c.ends_at > now),
    )


def _waiting(channel: ChatChannel, now: datetime):  # a Select of the columns listed
    return (
        select(
            announcement_deliveries.c.announcement_id,
            announcement_deliveries.c.user_id,
            users.c.telegram_user_id,
            users.c.language,
            announcements,
        )
        .join(
            announcements,
            announcements.c.announcement_id == announcement_deliveries.c.announcement_id,
        )
        .join(users, users.c.user_id == announcement_deliveries.c.user_id)
        .where(
            announcement_deliveries.c.channel == channel.value,
            announcement_deliveries.c.told_at.is_(None),
            is_live(now),
            is_owed(),
        )
        .order_by(announcements.c.published_at, announcement_deliveries.c.user_id)
    )


def _shown(row: Row[tuple[object, ...]]) -> ChatAnnouncement:
    texts = texts_from(row)
    language = language_of(row.language)
    return ChatAnnouncement(
        announcement_id=row.announcement_id,
        user_id=row.user_id,
        telegram_user_id=row.telegram_user_id,
        kind=AnnouncementKind(row.kind),
        language=language,
        text=texts.in_language(shown_language(language, texts.written())),
    )


async def telegram_due(
    connection: AsyncConnection,
    now: datetime,
    limit: int = DUE_PER_REQUEST,
    *,
    starts_on: date | None,
) -> list[ChatAnnouncement]:
    """The oldest waiting Telegram messages, oldest announcement first. `starts_on` is the
    plans' start (AVA_PLANS_START_ON); None: plans off."""
    query = _waiting(ChatChannel.TELEGRAM, now).where(users.c.telegram_user_id.is_not(None))
    due: list[ChatAnnouncement] = []
    # The limit counts only who is sent one: a page full of frozen people would hold up the rest.
    for row in await connection.execute(query):
        if len(due) == limit:
            break
        if not await is_frozen_for_not_paying(connection, row.user_id, now, starts_on):
            due.append(_shown(row))
    return due


async def whatsapp_owed(
    connection: AsyncConnection, user_id: uuid.UUID, now: datetime, *, starts_on: date | None
) -> list[ChatAnnouncement]:
    """What this person's next WhatsApp reply carries; nothing is marked yet."""
    query = _waiting(ChatChannel.WHATSAPP, now).where(announcement_deliveries.c.user_id == user_id)
    waiting = (await connection.execute(query)).all()
    if not waiting or await is_frozen_for_not_paying(connection, user_id, now, starts_on):
        return []
    return [_shown(row) for row in waiting]


async def mark_told_on_whatsapp(
    connection: AsyncConnection,
    user_id: uuid.UUID,
    announcement_ids: Sequence[uuid.UUID],
    now: datetime,
) -> int:
    """One reply told these announcements to this person; how many were still waiting."""
    if not announcement_ids:
        return 0
    marked = await connection.execute(
        update(announcement_deliveries)
        .where(
            announcement_deliveries.c.user_id == user_id,
            announcement_deliveries.c.announcement_id.in_(announcement_ids),
            announcement_deliveries.c.told_at.is_(None),
        )
        .values(told_at=now, outcome=DeliveryOutcome.SENT.value)
    )
    return marked.rowcount


async def told_counts(
    connection: AsyncConnection, announcement_ids: Sequence[uuid.UUID]
) -> dict[uuid.UUID, ToldCounts]:
    if not announcement_ids:
        return {}
    rows = await connection.execute(
        select(
            announcement_deliveries.c.announcement_id,
            announcement_deliveries.c.channel,
            announcement_deliveries.c.outcome,
            func.count().label("people"),
        )
        .where(announcement_deliveries.c.announcement_id.in_(announcement_ids))
        .group_by(
            announcement_deliveries.c.announcement_id,
            announcement_deliveries.c.channel,
            announcement_deliveries.c.outcome,
        )
    )
    tallies: dict[uuid.UUID, dict[str, int]] = {}
    for row in rows.all():
        key = f"{row.channel}_{row.outcome or 'waiting'}"
        tallies.setdefault(row.announcement_id, {})[key] = row.people
    return {announcement_id: ToldCounts(**tally) for announcement_id, tally in tallies.items()}
