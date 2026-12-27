"""Where a fixed reply goes, and how long a report lives (D98): a WhatsApp-only person's
reply waits for their next message and is handed over once; a done report goes 90 days
after it closed; deleting the person deletes their reports."""

import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select

from ava.content.report_tables import reports
from ava.deletion.retention import purge_expired
from ava.deletion.rows import delete_owner_rows
from ava.metadata.records import Owner
from ava.metadata.vocabulary import OwnerKind
from ava.reports.inbox import ReportChange, answer_report, change_report
from ava.reports.notices import DueReply, mark_replies_told, owed_replies
from ava.reports.sending import NewReport, send_report
from ava.reports.vocabulary import (
    DONE_RETENTION,
    ReplyKey,
    ReportChannel,
    ReportKind,
    ReportStatus,
)

from ...conftest import Databases
from ...support.ava_client import add_person
from ...support.whatsapp_people import connect_directly, new_lid

NOW = datetime(2026, 12, 22, 9, tzinfo=UTC)


async def _sent(
    databases: Databases, user_id: uuid.UUID, kind: ReportKind = ReportKind.BUG
) -> uuid.UUID:
    report = NewReport(user_id, kind, "The total looks wrong", ReportChannel.WHATSAPP, None)
    async with databases.app.begin() as connection:
        return (await send_report(connection, report, NOW, "dev")).report_id


async def _taken(databases: Databases, user_id: uuid.UUID) -> list[DueReply]:
    """Read and, as a reply that went, marked told."""
    async with databases.app.begin() as connection:
        owed = await owed_replies(connection, user_id)
        await mark_replies_told(connection, user_id, owed.report_ids)
        return owed.replies


async def _reports_of(databases: Databases, user_id: uuid.UUID) -> int:
    async with databases.owner.connect() as connection:
        found = await connection.scalar(select(func.count()).where(reports.c.user_id == user_id))
    return found or 0


async def _closed(databases: Databases, report_id: uuid.UUID, when: datetime) -> None:
    async with databases.app.begin() as connection:
        await change_report(connection, report_id, ReportChange(status=ReportStatus.DONE), when)


async def test_a_whatsapp_only_person_s_reply_waits_and_is_handed_over_once(
    databases: Databases,
) -> None:
    user_id = await add_person(databases.app)
    await connect_directly(databases.app, user_id, new_lid())
    report_id = await _sent(databases, user_id)
    async with databases.app.begin() as connection:
        target = await answer_report(connection, report_id, ReplyKey.ALREADY_KNOWN, NOW)
    assert target.telegram_user_id is None
    assert await _taken(databases, user_id) == [
        DueReply(target.reference, ReportKind.BUG, ReplyKey.ALREADY_KNOWN, None)
    ]
    assert await _taken(databases, user_id) == []


async def test_nothing_waits_for_someone_without_whatsapp(databases: Databases) -> None:
    user_id = await add_person(databases.app)
    report_id = await _sent(databases, user_id)
    async with databases.app.begin() as connection:
        await answer_report(connection, report_id, ReplyKey.FIXED, NOW)
    assert await _taken(databases, user_id) == []


async def test_a_done_report_is_deleted_90_days_after_it_closed(databases: Databases) -> None:
    user_id = await add_person(databases.app)
    await _closed(
        databases, await _sent(databases, user_id), NOW - DONE_RETENTION - timedelta(hours=1)
    )
    result = await purge_expired(databases.owner, NOW)
    assert result.closed_reports == 1
    assert await _reports_of(databases, user_id) == 0


async def test_a_report_done_under_90_days_ago_is_kept(databases: Databases) -> None:
    user_id = await add_person(databases.app)
    almost_due = NOW - DONE_RETENTION + timedelta(hours=1)
    await _closed(databases, await _sent(databases, user_id), almost_due)
    result = await purge_expired(databases.owner, NOW)
    assert result.closed_reports == 0
    assert await _reports_of(databases, user_id) == 1


async def test_a_report_not_done_is_kept_however_old(databases: Databases) -> None:
    user_id = await add_person(databases.app)
    await _sent(databases, user_id)
    await purge_expired(databases.owner, NOW + timedelta(days=365))
    assert await _reports_of(databases, user_id) == 1


async def test_deleting_a_person_deletes_their_reports(databases: Databases) -> None:
    user_id = await add_person(databases.app)
    someone_else = await add_person(databases.app)
    await _sent(databases, user_id)
    await _sent(databases, someone_else)
    async with databases.owner.begin() as connection:
        await delete_owner_rows(connection, Owner(kind=OwnerKind.USER, owner_id=user_id))
    assert await _reports_of(databases, user_id) == 0
    assert await _reports_of(databases, someone_else) == 1
