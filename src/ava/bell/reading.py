"""What one person's bell holds, and marking it seen (D142).

The bell lists the newest of the person's own notices and of the live announcements, and
counts every unread one. Someone who joined after an announcement doesn't meet it: their
bell starts when they joined, but a maintenance notice still running shows to everyone.
Opening it marks read only what the panel showed: the web sends the newest item's time,
and anything newer (added between the load and the opening) stays unread.
"""

import uuid
from dataclasses import dataclass
from datetime import datetime
from typing import Final

from sqlalchemy import ColumnElement, and_, func, or_, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.bell.announcement_rows import AnnouncementTexts, texts_from
from ava.bell.deliveries import is_live
from ava.bell.kinds import NoticeKind, NoticeValue
from ava.bell.payers import payers_of
from ava.bell.vocabulary import AnnouncementKind
from ava.content.bell_tables import announcements, bell_marks, person_notices
from ava.content.tables import users
from ava.payments.payer_names import ShownPayer

BELL_ITEMS: Final = 30  # a panel's worth; older ones stay until the purge (retention.py)


@dataclass(frozen=True)
class BellNotice:
    """One of the person's own notices, as the bell shows it."""

    notice_id: uuid.UUID
    kind: NoticeKind
    values: dict[str, NoticeValue]
    created_at: datetime
    is_read: bool
    payer: ShownPayer | None  # who sent the proof, for PROOF_WAITING only; None otherwise or gone


@dataclass(frozen=True)
class BellAnnouncement:
    """A live announcement, as the bell shows it: the web picks the text by its language."""

    announcement_id: uuid.UUID
    kind: AnnouncementKind
    texts: AnnouncementTexts
    published_at: datetime
    ends_at: datetime | None  # maintenance only
    is_read: bool


@dataclass(frozen=True)
class Bell:
    """The newest notices and announcements, and how many of all of them are unread."""

    notices: list[BellNotice]
    announcements: list[BellAnnouncement]
    unread: int


def _kind_of(stored: str) -> NoticeKind | None:
    """The kind, or None for one this version doesn't know (an older or newer release)."""
    try:
        return NoticeKind(stored)
    except ValueError:
        return None


def values_from(stored: object) -> dict[str, NoticeValue]:
    """The stored JSON object's values that a notice may carry; anything else is left out."""
    if not isinstance(stored, dict):
        return {}
    kept: dict[str, NoticeValue] = {}
    for key, value in stored.items():  # pyright: ignore[reportUnknownVariableType] -- JSONB is untyped; narrowed here
        if isinstance(key, str) and (value is None or isinstance(value, str | int | bool)):
            kept[key] = value
    return kept


def _payer(
    kind: NoticeKind, values: dict[str, NoticeValue], payers: dict[str, ShownPayer]
) -> ShownPayer | None:
    if kind != NoticeKind.PROOF_WAITING:
        return None
    return payers.get(str(values.get("request_id")))


async def _bell_start(
    connection: AsyncConnection, user_id: uuid.UUID
) -> tuple[datetime, datetime | None]:
    """When they joined, and how far they have seen (None: never opened). A newcomer's bell
    starts when they joined, so the old announcements aren't theirs; a maintenance one still
    running is, and stays unread until they open the bell."""
    row = (
        await connection.execute(
            select(users.c.created_at, bell_marks.c.seen_through)
            .outerjoin(bell_marks, bell_marks.c.user_id == users.c.user_id)
            .where(users.c.user_id == user_id)
        )
    ).one()
    return row.created_at, row.seen_through


def _shown_to(joined: datetime, now: datetime) -> ColumnElement[bool]:
    is_running_maintenance = announcements.c.kind == AnnouncementKind.MAINTENANCE.value
    return and_(is_live(now), or_(announcements.c.published_at >= joined, is_running_maintenance))


async def _announcements_of(
    connection: AsyncConnection, user_id: uuid.UUID, now: datetime
) -> tuple[list[BellAnnouncement], int]:
    joined, seen_through = await _bell_start(connection, user_id)
    rows = await connection.execute(
        select(announcements)
        .where(_shown_to(joined, now))
        .order_by(announcements.c.published_at.desc())
        .limit(BELL_ITEMS)
    )
    shown = [
        BellAnnouncement(
            announcement_id=row.announcement_id,
            kind=AnnouncementKind(row.kind),
            texts=texts_from(row),
            published_at=row.published_at,
            ends_at=row.ends_at,
            is_read=seen_through is not None and row.published_at <= seen_through,
        )
        for row in rows.all()
    ]
    unread_query = select(func.count()).where(_shown_to(joined, now))
    if seen_through is not None:
        unread_query = unread_query.where(announcements.c.published_at > seen_through)
    return shown, await connection.scalar(unread_query) or 0


async def bell_of(connection: AsyncConnection, user_id: uuid.UUID, now: datetime) -> Bell:
    rows = (
        await connection.execute(
            select(person_notices)
            .where(person_notices.c.user_id == user_id)
            .order_by(person_notices.c.created_at.desc(), person_notices.c.notice_id.desc())
            .limit(BELL_ITEMS)
        )
    ).all()
    unread_query = select(func.count()).where(
        person_notices.c.user_id == user_id, person_notices.c.read_at.is_(None)
    )
    unread = await connection.scalar(unread_query) or 0
    payers = await payers_of(connection, [values_from(row.notice_values) for row in rows])
    notices: list[BellNotice] = []
    for row in rows:
        kind = _kind_of(row.kind)
        if kind is None:
            continue
        values = values_from(row.notice_values)
        notices.append(
            BellNotice(
                notice_id=row.notice_id,
                kind=kind,
                values=values,
                created_at=row.created_at,
                is_read=row.read_at is not None,
                payer=_payer(kind, values, payers),
            )
        )
    shown_announcements, unread_announcements = await _announcements_of(connection, user_id, now)
    return Bell(notices, shown_announcements, unread + unread_announcements)


async def mark_seen(
    connection: AsyncConnection, user_id: uuid.UUID, up_to: datetime, now: datetime
) -> None:
    """Marks read what the panel showed: every notice and announcement up to `up_to`, never
    past now."""
    seen_through = min(up_to, now)
    await connection.execute(
        update(person_notices)
        .where(
            person_notices.c.user_id == user_id,
            person_notices.c.read_at.is_(None),
            person_notices.c.created_at <= seen_through,
        )
        .values(read_at=now)
    )
    marked = insert(bell_marks).values(user_id=user_id, seen_through=seen_through)
    # Never backwards: an older panel's seen can't make read items unread again.
    furthest = func.greatest(bell_marks.c.seen_through, marked.excluded.seen_through)
    await connection.execute(
        marked.on_conflict_do_update(
            index_elements=[bell_marks.c.user_id], set_={"seen_through": furthest}
        )
    )
