"""The bell doesn't grow for ever (D142): the purge drops read notices after 90 days and
every notice after a year, and keeps the rest."""

import uuid
from datetime import UTC, datetime

from sqlalchemy import select, update

from ava.bell.kinds import NoticeKind
from ava.bell.person_notices import add_notice
from ava.bell.retention import NOTICE_RETENTION, READ_NOTICE_RETENTION, forget_old_notices
from ava.content.bell_tables import person_notices

from ...conftest import Databases
from ...support.ava_client import add_person

NOW = datetime(2027, 6, 1, tzinfo=UTC)
A_DAY = READ_NOTICE_RETENTION / 90


async def _notice(
    databases: Databases, created_at: datetime, read_at: datetime | None
) -> uuid.UUID:
    user_id = await add_person(databases.app)
    async with databases.app.begin() as connection:
        notice_id = await add_notice(connection, user_id, NoticeKind.PLAN_DELETION_SOON, {})
        await connection.execute(
            update(person_notices)
            .where(person_notices.c.notice_id == notice_id)
            .values(created_at=created_at, read_at=read_at)
        )
    assert notice_id is not None
    return notice_id


async def _kept(databases: Databases) -> set[uuid.UUID]:
    async with databases.owner.begin() as connection:
        await forget_old_notices(connection, NOW)
        rows = await connection.execute(select(person_notices.c.notice_id))
        return {row.notice_id for row in rows.all()}


async def test_a_notice_read_over_90_days_ago_is_purged(databases: Databases) -> None:
    long_read = NOW - READ_NOTICE_RETENTION - A_DAY
    old_read = await _notice(databases, long_read - A_DAY, long_read)
    assert old_read not in await _kept(databases)


async def test_a_notice_read_recently_is_kept(databases: Databases) -> None:
    recent = await _notice(databases, NOW - 100 * A_DAY, NOW - 10 * A_DAY)
    assert recent in await _kept(databases)


async def test_an_unread_notice_is_kept_until_its_year_is_over(databases: Databases) -> None:
    unread_young = await _notice(databases, NOW - 200 * A_DAY, None)
    unread_old = await _notice(databases, NOW - NOTICE_RETENTION - A_DAY, None)
    kept = await _kept(databases)
    assert (unread_young in kept, unread_old in kept) == (True, False)
