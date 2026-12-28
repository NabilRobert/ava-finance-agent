"""Sending an announcement out (D142): the preview, publishing it, and taking it down.

Publishing is one transaction: the published time and every chat delivery are kept together
or not at all. It needs the draft's `updated_at` as the preview showed it, so a draft
changed since can't go out unread. A small one goes to the bell only; big and maintenance
also queue one delivery per owed person on their chat (owed.py), sent by the bot and by
WhatsApp's next reply (deliveries.py).
"""

import uuid
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import func, literal, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.agreement.chat_notice import language_of
from ava.bell.announcement_rows import Announcement
from ava.bell.drafts import AnnouncementProblemError, announcement_by_id
from ava.bell.owed import chat_channel, is_owed, owed_on_a_chat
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


async def preview_of(connection: AsyncConnection, announcement_id: uuid.UUID) -> Preview:
    announcement = await announcement_by_id(connection, announcement_id)
    by_channel: dict[str, int] = {}
    if announcement.kind in CHAT_KINDS:
        owed = select(chat_channel().label("channel")).where(owed_on_a_chat()).subquery()
        rows = await connection.execute(
            select(owed.c.channel, func.count().label("people")).group_by(owed.c.channel)
        )
        by_channel = {row.channel: row.people for row in rows.all()}
    return Preview(
        announcement=announcement,
        telegram=by_channel.get(ChatChannel.TELEGRAM, 0),
        whatsapp=by_channel.get(ChatChannel.WHATSAPP, 0),
        languages=await _languages(connection, announcement),
    )


async def _languages(
    connection: AsyncConnection, announcement: Announcement
) -> list[LanguageReach]:
    rows = await connection.execute(
        select(users.c.language, func.count()).where(is_owed()).group_by(users.c.language)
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
    is_plans_on: bool,
) -> Announcement:
    """Publishes the draft the preview showed; raises AnnouncementProblemError otherwise."""
    announcement = await announcement_by_id(connection, announcement_id, for_update=True)
    _check_publishable(announcement, seen_updated_at, now, is_plans_on)
    await connection.execute(
        update(announcements)
        .where(announcements.c.announcement_id == announcement_id)
        .values(published_at=now)
    )
    if announcement.kind in CHAT_KINDS:
        await _queue_chats(connection, announcement_id, now)
    return await announcement_by_id(connection, announcement_id)


def _check_publishable(
    announcement: Announcement, seen_updated_at: datetime, now: datetime, is_plans_on: bool
) -> None:
    if announcement.published_at is not None:
        raise AnnouncementProblemError("not_a_draft")
    if announcement.updated_at != seen_updated_at:
        raise AnnouncementProblemError("changed")
    if not is_plans_on:  # the bell isn't shown before the start (D142)
        raise AnnouncementProblemError("plans_off")
    if announcement.ends_at is not None and announcement.ends_at <= now:
        raise AnnouncementProblemError("ends_at_past")


async def _queue_chats(
    connection: AsyncConnection, announcement_id: uuid.UUID, now: datetime
) -> None:
    owed_people = select(
        literal(announcement_id).label("announcement_id"),
        users.c.user_id,
        chat_channel().label("channel"),
        literal(now).label("queued_at"),
    ).where(owed_on_a_chat())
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
