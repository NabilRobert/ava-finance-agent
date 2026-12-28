"""The admin's announcements before they go out (D142): write, change, delete, and list.

A draft reaches nobody: nothing is queued, and the bell shows only published ones. Only a
draft can be changed or deleted; once published it can only be taken down (publishing.py).
"""

import uuid
from dataclasses import dataclass
from datetime import datetime
from typing import Final, Literal

from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.bell.announcement_rows import Announcement, AnnouncementTexts, announcement_from
from ava.bell.vocabulary import AnnouncementKind
from ava.content.bell_tables import announcements

LISTED: Final = 50  # the admin's page; older ones stay in the table

type DraftProblemCode = Literal[
    "not_a_draft", "not_found", "ends_at_required", "ends_at_not_allowed"
]


class AnnouncementProblemError(Exception):
    """Why an announcement can't be changed as asked; the code goes back to the admin."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


@dataclass(frozen=True)
class DraftChoice:
    """What the admin wrote."""

    kind: AnnouncementKind
    texts: AnnouncementTexts
    ends_at: datetime | None  # required for maintenance, refused for the others


def _checked(choice: DraftChoice) -> DraftChoice:
    is_maintenance = choice.kind == AnnouncementKind.MAINTENANCE
    if is_maintenance and choice.ends_at is None:
        raise AnnouncementProblemError("ends_at_required")
    if not is_maintenance and choice.ends_at is not None:
        raise AnnouncementProblemError("ends_at_not_allowed")
    return choice


async def create_draft(
    connection: AsyncConnection, choice: DraftChoice, admin_id: uuid.UUID, now: datetime
) -> Announcement:
    checked = _checked(choice)
    announcement_id = uuid.uuid4()
    await connection.execute(
        announcements.insert().values(
            announcement_id=announcement_id,
            kind=checked.kind.value,
            ends_at=checked.ends_at,
            created_by=admin_id,
            created_at=now,
            updated_at=now,
            **checked.texts.columns(),
        )
    )
    return await announcement_by_id(connection, announcement_id)


async def update_draft(
    connection: AsyncConnection, announcement_id: uuid.UUID, choice: DraftChoice, now: datetime
) -> Announcement:
    checked = _checked(choice)
    changed = await connection.execute(
        update(announcements)
        .where(
            announcements.c.announcement_id == announcement_id,
            announcements.c.published_at.is_(None),
        )
        .values(
            kind=checked.kind.value,
            ends_at=checked.ends_at,
            updated_at=now,
            **checked.texts.columns(),
        )
    )
    if changed.rowcount == 0:
        await _refuse_why(connection, announcement_id)
    return await announcement_by_id(connection, announcement_id)


async def delete_draft(connection: AsyncConnection, announcement_id: uuid.UUID) -> None:
    deleted = await connection.execute(
        delete(announcements).where(
            announcements.c.announcement_id == announcement_id,
            announcements.c.published_at.is_(None),
        )
    )
    if deleted.rowcount == 0:
        await _refuse_why(connection, announcement_id)


async def _refuse_why(connection: AsyncConnection, announcement_id: uuid.UUID) -> None:
    await announcement_by_id(connection, announcement_id)  # not_found when there's none
    raise AnnouncementProblemError("not_a_draft")


async def announcement_by_id(
    connection: AsyncConnection, announcement_id: uuid.UUID, *, for_update: bool = False
) -> Announcement:
    query = select(announcements).where(announcements.c.announcement_id == announcement_id)
    if for_update:
        query = query.with_for_update()
    row = (await connection.execute(query)).first()
    if row is None:
        raise AnnouncementProblemError("not_found")
    return announcement_from(row)


async def newest_announcements(connection: AsyncConnection) -> list[Announcement]:
    rows = await connection.execute(
        select(announcements)
        .order_by(announcements.c.created_at.desc(), announcements.c.announcement_id.desc())
        .limit(LISTED)
    )
    return [announcement_from(row) for row in rows.all()]
