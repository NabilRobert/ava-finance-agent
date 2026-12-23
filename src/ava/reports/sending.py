"""A person sending a report or an idea (D98), from any channel.

Two checks before anything is kept:

- **No card or account numbers.** The text runs through the same check as an entry
  (`parsing/sensitive.py: looks_sensitive`); one that looks like a card, account or ID
  number is refused and nothing is stored, so a number typed into a report can't sit in
  the admin's inbox.
- **Five a day,** counted in Postgres from the person's own midnight, like the daily
  questions (`limits/rate_limits.py`), so a restart can't hand out five more.

Ava stamps its own app version on the row, so no channel has to send one.
"""

import uuid
from dataclasses import dataclass
from datetime import datetime
from typing import Literal

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.content.report_tables import reports
from ava.content.tables import users
from ava.limits.rate_limits import local_midnight
from ava.parsing.sensitive import looks_sensitive
from ava.reports.reference import FiledReport, file_report
from ava.reports.vocabulary import REPORTS_PER_DAY, ReportChannel, ReportKind

ReportRefusal = Literal["sensitive_number", "daily_limit"]
"""Why a report wasn't kept: it looked like a card or account number, or it was the sixth
today."""


class ReportRefusedError(Exception):
    """A report Yosan won't keep, with the reason the channel shows."""

    def __init__(self, reason: ReportRefusal) -> None:
        super().__init__(reason)
        self.reason: ReportRefusal = reason


@dataclass(frozen=True)
class NewReport:
    """One report as a channel sends it; the text is already within MAX_REPORT_CHARS."""

    user_id: uuid.UUID
    kind: ReportKind
    text: str
    channel: ReportChannel
    page: str | None  # the web path it was sent from; None from a chat


async def reports_sent_today(connection: AsyncConnection, user_id: uuid.UUID, now: datetime) -> int:
    """Reports the person sent since their own local midnight."""
    midnight = await local_midnight(connection, user_id, now)
    sent = await connection.scalar(
        select(func.count()).where(reports.c.user_id == user_id, reports.c.sent_at >= midnight)
    )
    return sent or 0


async def send_report(
    connection: AsyncConnection, report: NewReport, now: datetime, app_version: str
) -> FiledReport:
    """Keeps the report and returns its id and reference, or raises ReportRefusedError."""
    if looks_sensitive(report.text):
        raise ReportRefusedError("sensitive_number")
    # Two reports sent at once would both count four and both be kept: holding the person's
    # row until this transaction ends makes the second wait for the first's count.
    await connection.execute(
        select(users.c.user_id).where(users.c.user_id == report.user_id).with_for_update()
    )
    if await reports_sent_today(connection, report.user_id, now) >= REPORTS_PER_DAY:
        raise ReportRefusedError("daily_limit")
    return await file_report(
        connection,
        {
            "user_id": report.user_id,
            "kind": report.kind,
            "text": report.text,
            "channel": report.channel,
            "page": report.page,
            "app_version": app_version,
            "sent_at": now,
        },
    )
