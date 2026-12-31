"""Sending an announcement out (D142): the preview, publishing it, and taking it down.

Publishing is one transaction: the published time and every chat delivery are kept together
or not at all. It needs the draft's `updated_at` as the preview showed it, so a draft
changed since can't go out unread. A small one goes to the bell only; big and maintenance
also queue one delivery per owed person on their chat (owed.py), sent by the bot and by
WhatsApp's next reply (deliveries.py).
"""

import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, datetime

from sqlalchemy import func, literal, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.agreement.chat_notice import language_of
from ava.bell.announcement_rows import Announcement
from ava.bell.drafts import AnnouncementProblemError, announcement_by_id
from ava.bell.owed import chat_channel, frozen_for_not_paying, is_owed, owed_on_a_chat
from ava.bell.vocabulary import (
    CHAT_KINDS,
    AnnouncementState,
    ChatChannel,
    TextLanguage,
    shown_language,
)
from ava.content.bell_tables import announcement_deliveries, announcements
from ava.content.tables import users


@dataclass(frozen=True)
class LanguageReach:
    """How many owed people read `language`, and the text they get."""

    language: TextLanguage
    shown_in: TextLanguage
    people: int


@dataclass(frozen=True)
class Preview:
    announcement: Announcement
    telegram: int  # chat messages it would send now; 0 for a small one
    whatsapp: int
    languages: list[LanguageReach]


async def preview_of(
    connection: AsyncConnection,
    announcement_id: uuid.UUID,
    now: datetime,
    *,
    starts_on: date | None,
) -> Preview:
    """Who publishing it now would reach. `starts_on` is the plans' start
    (AVA_PLANS_START_ON); None: plans off."""
    announcement = await announcement_by_id(connection, announcement_id)
    frozen = await frozen_for_not_paying(connection, now, starts_on)
    by_channel: dict[str, int] = {}
    if announcement.kind in CHAT_KINDS:
        is_told = owed_on_a_chat() & users.c.user_id.not_in(frozen)
        owed = select(chat_channel().label("channel")).where(is_told).subquery()
        rows = await connection.execute(
            select(owed.c.channel, func.count().label("people")).group_by(owed.c.channel)
        )
        by_channel = {row.channel: row.people for row in rows.all()}
    return Preview(
        announcement=announcement,
        telegram=by_channel.get(ChatChannel.TELEGRAM, 0),
        whatsapp=by_channel.get(ChatChannel.WHATSAPP, 0),
        languages=await _languages(connection, announcement, frozen),
    )


async def _languages(
    connection: AsyncConnection, announcement: Announcement, frozen: Sequence[uuid.UUID]
) -> list[LanguageReach]:
    rows = await connection.execute(
        select(users.c.language, func.count())
        .where(is_owed(), users.c.user_id.not_in(frozen))
        .group_by(users.c.language)
    )
    counted: dict[TextLanguage, int] = {}
    for stored, people in rows.all():
        language = language_of(stored)
        counted[language] = counted.get(language, 0) + people
    written = announcement.texts.written()
    return [
        LanguageReach(language, shown_language(language, written), people)
        for language, people in sorted(counted.items())
    ]


async def publish(
    connection: AsyncConnection,
    announcement_id: uuid.UUID,
    seen_updated_at: datetime,
    now: datetime,
    *,
    starts_on: date | None,
) -> Announcement:
    """Publishes the draft the preview showed; raises AnnouncementProblemError otherwise.
    `starts_on` is the plans' start (AVA_PLANS_START_ON); None: plans off."""
    announcement = await announcement_by_id(connection, announcement_id, for_update=True)
    _check_publishable(announcement, seen_updated_at, now)
    await connection.execute(
        update(announcements)
        .where(announcements.c.announcement_id == announcement_id)
        .values(published_at=now)
    )
    if announcement.kind in CHAT_KINDS:
        frozen = await frozen_for_not_paying(connection, now, starts_on)
        await _queue_chats(connection, announcement_id, now, frozen)
    return await announcement_by_id(connection, announcement_id)


def _check_publishable(
    announcement: Announcement, seen_updated_at: datetime, now: datetime
) -> None:
    if announcement.published_at is not None:
        raise AnnouncementProblemError("not_a_draft")
    if announcement.updated_at != seen_updated_at:
        raise AnnouncementProblemError("changed")
    if announcement.ends_at is not None and announcement.ends_at <= now:
        raise AnnouncementProblemError("ends_at_past")


async def _queue_chats(
    connection: AsyncConnection,
    announcement_id: uuid.UUID,
    now: datetime,
    frozen: Sequence[uuid.UUID],
) -> None:
    """`frozen`: those frozen for not paying, who are left out."""
    owed_people = select(
        literal(announcement_id).label("announcement_id"),
        users.c.user_id,
        chat_channel().label("channel"),
        literal(now).label("queued_at"),
    ).where(owed_on_a_chat(), users.c.user_id.not_in(frozen))
    columns = ["announcement_id", "user_id", "channel", "queued_at"]
    await connection.execute(
        insert(announcement_deliveries).from_select(columns, owed_people).on_conflict_do_nothing()
    )


async def take_down(
    connection: AsyncConnection, announcement_id: uuid.UUID, now: datetime
) -> Announcement:
    """Takes a live one out of the bell; its unsent chat messages are no longer sent."""
    announcement = await announcement_by_id(connection, announcement_id, for_update=True)
    if announcement.state_at(now) != AnnouncementState.LIVE:
        raise AnnouncementProblemError("not_live")
    await connection.execute(
        update(announcements)
        .where(announcements.c.announcement_id == announcement_id)
        .values(taken_down_at=now)
    )
    return await announcement_by_id(connection, announcement_id)
