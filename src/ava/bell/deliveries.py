"""An announcement's chat messages (D142): what is waiting on Telegram and on WhatsApp, and
marking each one told.

Each person's row is queued once, at publishing (publishing.py), and marked once it went or
can never go, so a restart halfway, or the bot asking again every minute, sends nobody
twice. What is waiting is read again each time: a row of an announcement taken down or
ended, or of someone no longer owed it (frozen, blocked, deleting since), is not sent.
"""

import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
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
    connection: AsyncConnection, now: datetime, limit: int = DUE_PER_REQUEST
) -> list[ChatAnnouncement]:
    """The oldest waiting Telegram messages, oldest announcement first."""
    query = _waiting(ChatChannel.TELEGRAM, now).where(users.c.telegram_user_id.is_not(None))
    rows = await connection.execute(query.limit(limit))
    return [_shown(row) for row in rows.all()]


async def whatsapp_owed(
    connection: AsyncConnection, user_id: uuid.UUID, now: datetime
) -> list[ChatAnnouncement]:
    """What this person's next WhatsApp reply carries; nothing is marked yet."""
    query = _waiting(ChatChannel.WHATSAPP, now).where(announcement_deliveries.c.user_id == user_id)
    rows = await connection.execute(query)
    return [_shown(row) for row in rows.all()]


async def mark_told(
    connection: AsyncConnection,
    announcement_id: uuid.UUID,
    user_ids: Sequence[uuid.UUID],
    outcome: DeliveryOutcome,
    now: datetime,
) -> int:
    """Marks these people's rows told; how many were still waiting. A second mark changes
    nothing, so a repeated call can't make a sent message count twice."""
    if not user_ids:
        return 0
    marked = await connection.execute(
        update(announcement_deliveries)
        .where(
            announcement_deliveries.c.announcement_id == announcement_id,
            announcement_deliveries.c.user_id.in_(user_ids),
            announcement_deliveries.c.told_at.is_(None),
        )
        .values(told_at=now, outcome=outcome.value)
    )
    return marked.rowcount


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
