"""Sending a report (D98): kept with Ava's version, refused when it looks like a card or
account number, and five a day per person from their own midnight."""

import asyncio
import uuid
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import func, select, update

from ava.content.report_tables import reports
from ava.content.tables import users
from ava.reports.sending import NewReport, ReportRefusedError, send_report
from ava.reports.vocabulary import REPORTS_PER_DAY, ReportChannel, ReportKind

from ...conftest import Databases
from ...support.ava_client import add_person

NOW = datetime(2026, 12, 22, 9, tzinfo=UTC)
VERSION = "139d43a"


def _report(user_id: uuid.UUID, text: str = "The Insights chart is empty") -> NewReport:
    return NewReport(user_id, ReportKind.BUG, text, ReportChannel.WEB, "/insights")


async def _send(databases: Databases, report: NewReport, now: datetime = NOW) -> uuid.UUID:
    async with databases.app.begin() as connection:
        return (await send_report(connection, report, now, VERSION)).report_id


async def _count(databases: Databases, user_id: uuid.UUID) -> int:
    async with databases.app.connect() as connection:
        found = await connection.scalar(select(func.count()).where(reports.c.user_id == user_id))
    return found or 0


async def test_a_report_is_kept_new_with_its_channel_page_and_version(
    databases: Databases,
) -> None:
    user_id = await add_person(databases.app)
    report_id = await _send(databases, _report(user_id))
    async with databases.app.connect() as connection:
        row = (
            await connection.execute(select(reports).where(reports.c.report_id == report_id))
        ).one()
    assert (row.kind, row.channel, row.page, row.app_version) == (
        "bug",
        "web",
        "/insights",
        VERSION,
    )
    assert (row.status, row.closed_at, row.reply) == ("new", None, None)


async def test_a_report_with_a_card_number_is_refused_and_not_kept(databases: Databases) -> None:
    user_id = await add_person(databases.app)
    with pytest.raises(ReportRefusedError) as refused:
        await _send(databases, _report(user_id, "my card 4111 1111 1111 1111 was charged"))
    assert refused.value.reason == "sensitive_number"
    assert await _count(databases, user_id) == 0


async def test_the_sixth_report_of_the_day_is_refused(databases: Databases) -> None:
    user_id = await add_person(databases.app)
    for _ in range(REPORTS_PER_DAY):
        await _send(databases, _report(user_id))
    with pytest.raises(ReportRefusedError) as refused:
        await _send(databases, _report(user_id))
    assert refused.value.reason == "daily_limit"
    assert await _count(databases, user_id) == REPORTS_PER_DAY


async def test_the_count_starts_again_at_the_person_s_own_midnight(databases: Databases) -> None:
    user_id = await add_person(databases.app)
    async with databases.app.begin() as connection:
        await connection.execute(
            update(users).where(users.c.user_id == user_id).values(time_zone="Asia/Jakarta")
        )
    late_evening = datetime(2026, 12, 22, 16, 30, tzinfo=UTC)  # 23:30 in Jakarta
    for _ in range(REPORTS_PER_DAY):
        await _send(databases, _report(user_id), late_evening)
    after_midnight = late_evening + timedelta(hours=1)  # 00:30 the next day in Jakarta
    await _send(databases, _report(user_id), after_midnight)
    assert await _count(databases, user_id) == REPORTS_PER_DAY + 1


async def test_a_report_sent_while_another_is_unsaved_waits_and_is_counted(
    databases: Databases,
) -> None:
    user_id = await add_person(databases.app)
    for _ in range(REPORTS_PER_DAY - 1):
        await _send(databases, _report(user_id))
    async with databases.app.connect() as first:
        await first.begin()
        await send_report(first, _report(user_id), NOW, VERSION)  # the fifth, not committed
        second = asyncio.create_task(_send(databases, _report(user_id)))
        await asyncio.sleep(0.3)  # long enough for the second to reach its count
        await first.commit()
    with pytest.raises(ReportRefusedError):
        await second
    assert await _count(databases, user_id) == REPORTS_PER_DAY
