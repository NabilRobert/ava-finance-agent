"""The admin's inbox of reports (D98): read them, mark them, and answer with a fixed reply.

Only admin routes call this. A report is new until the admin marks it seen or done; done
starts the 90 days after which the purge deletes it, and reopening it clears that date.
Answering picks one of the fixed replies that fit the report's kind (`REPLIES_FOR`), once
per report, and closes it unless it asks for more detail.

Answering returns who to tell and in which language. The caller tells them on Telegram;
someone whose only chat is WhatsApp is marked `whatsapp_due` instead, and hears it with
their next reply (`notices.py`), as the admin's entry fixes are (D89).
"""

import uuid
from dataclasses import dataclass
from datetime import datetime
from typing import Literal

from sqlalchemy import ColumnElement, Select, func, select, update
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.content.report_tables import reports
from ava.content.tables import users
from ava.reports.vocabulary import (
    OPEN_AFTER_REPLY,
    REPLIES_FOR,
    ReplyKey,
    ReportChannel,
    ReportKind,
    ReportStatus,
)
from ava.whatsapp.notices import is_whatsapp_only

MAX_LISTED = 200  # one screen's worth, newest first; older ones are reached by filtering


@dataclass(frozen=True)
class InboxFilter:
    """Which reports to list; None means any."""

    kind: ReportKind | None = None
    status: ReportStatus | None = None


@dataclass(frozen=True)
class InboxRow:
    """One report as the admin's inbox shows it."""

    report_id: uuid.UUID
    user_id: uuid.UUID
    kind: ReportKind
    text: str
    channel: ReportChannel
    page: str | None  # None: sent from a chat
    app_version: str
    sent_at: datetime
    status: ReportStatus
    closed_at: datetime | None  # None: not done
    note: str | None  # None: the admin wrote none
    reply: ReplyKey | None  # None: not answered yet
    replied_at: datetime | None  # None: not answered yet


@dataclass(frozen=True)
class ReportChange:
    """The admin's status and note; None leaves that one as it is, and an empty note clears it."""

    status: ReportStatus | None = None
    note: str | None = None


@dataclass(frozen=True)
class ReplyTarget:
    """Who to tell about a fixed reply, and in which words."""

    user_id: uuid.UUID
    kind: ReportKind
    reply: ReplyKey
    telegram_user_id: int | None  # None: no Telegram, so WhatsApp's queue tells them
    language: str | None  # None until they picked one


ReplyProblem = Literal["no_such_report", "already_answered", "reply_does_not_fit"]
"""Why a reply wasn't sent: an unknown id, a report answered before, or a reply meant for
the other kind."""


class ReplyRefusedError(Exception):
    """A reply Yosan won't send, with its reason."""

    def __init__(self, problem: ReplyProblem) -> None:
        super().__init__(problem)
        self.problem: ReplyProblem = problem


def _listed(chosen: InboxFilter) -> Select[tuple[object, ...]]:
    query = select(reports).order_by(reports.c.sent_at.desc()).limit(MAX_LISTED)
    if chosen.kind is not None:
        query = query.where(reports.c.kind == chosen.kind)
    if chosen.status is not None:
        query = query.where(reports.c.status == chosen.status)
    return query


async def list_reports(connection: AsyncConnection, chosen: InboxFilter) -> list[InboxRow]:
    """The reports the filter picks, newest first, at most MAX_LISTED."""
    rows = (await connection.execute(_listed(chosen))).mappings().all()
    listed: list[InboxRow] = []
    for row in rows:
        listed.append(
            InboxRow(
                report_id=row["report_id"],
                user_id=row["user_id"],
                kind=ReportKind(row["kind"]),
                text=row["text"],
                channel=ReportChannel(row["channel"]),
                page=row["page"],
                app_version=row["app_version"],
                sent_at=row["sent_at"],
                status=ReportStatus(row["status"]),
                closed_at=row["closed_at"],
                note=row["note"],
                reply=ReplyKey(row["reply"]) if row["reply"] else None,
                replied_at=row["replied_at"],
            )
        )
    return listed


async def count_new(connection: AsyncConnection) -> int:
    """How many reports the admin hasn't opened yet: the badge's number."""
    found = await connection.scalar(
        select(func.count()).where(reports.c.status == ReportStatus.NEW)
    )
    return found or 0


def _closed_at(status: ReportStatus, now: datetime) -> ColumnElement[datetime] | None:
    """When a report closes: its first closing date if it had one, so a second "done"
    doesn't restart the 90 days; None while it's open."""
    if status is not ReportStatus.DONE:
        return None
    return func.coalesce(reports.c.closed_at, now)


async def change_report(
    connection: AsyncConnection, report_id: uuid.UUID, change: ReportChange, now: datetime
) -> bool:
    """Sets the status and note; False for an unknown report."""
    values: dict[str, object] = {}
    if change.note is not None:
        values["note"] = change.note.strip() or None
    if change.status is not None:
        values["status"] = change.status
        values["closed_at"] = _closed_at(change.status, now)
    query = update(reports).where(reports.c.report_id == report_id).returning(reports.c.report_id)
    if values:
        query = query.values(values)
    else:  # nothing to change: still says whether the report exists
        query = query.values(status=reports.c.status)
    changed = await connection.scalar(query)
    return changed is not None


async def _locked_report(
    connection: AsyncConnection, report_id: uuid.UUID
) -> tuple[uuid.UUID, ReportKind, str | None] | None:
    """The report's owner, kind and reply so far, held until this transaction ends, so two
    clicks can't both send a reply."""
    row = (
        await connection.execute(
            select(reports.c.user_id, reports.c.kind, reports.c.reply)
            .where(reports.c.report_id == report_id)
            .with_for_update()
        )
    ).one_or_none()
    if row is None:
        return None
    return row.user_id, ReportKind(row.kind), row.reply


async def answer_report(
    connection: AsyncConnection, report_id: uuid.UUID, reply: ReplyKey, now: datetime
) -> ReplyTarget:
    """Records the fixed reply and returns who to tell, or raises ReplyRefusedError."""
    found = await _locked_report(connection, report_id)
    if found is None:
        raise ReplyRefusedError("no_such_report")
    user_id, kind, earlier_reply = found
    if earlier_reply is not None:
        raise ReplyRefusedError("already_answered")
    if reply not in REPLIES_FOR[kind]:
        raise ReplyRefusedError("reply_does_not_fit")
    status = ReportStatus.SEEN if reply in OPEN_AFTER_REPLY else ReportStatus.DONE
    is_whatsapp_due = await is_whatsapp_only(connection, user_id)
    await connection.execute(
        update(reports)
        .where(reports.c.report_id == report_id)
        .values(
            reply=reply,
            replied_at=now,
            status=status,
            closed_at=_closed_at(status, now),
            whatsapp_due=is_whatsapp_due,
        )
    )
    person = (
        await connection.execute(
            select(users.c.telegram_user_id, users.c.language).where(users.c.user_id == user_id)
        )
    ).one()
    return ReplyTarget(user_id, kind, reply, person.telegram_user_id, person.language)
