"""Replies owed to someone whose only chat is WhatsApp (D98, after D89).

Yosan never starts a WhatsApp chat, so a reply the bot would send on Telegram waits as
`reports.whatsapp_due` and comes with the person's next message, beside the admin's entry
fixes (`ava/whatsapp/notices.py`). The mark is cleared only once the service says the
reply went (bug 139): a crash between the two tells a reply twice, which beats losing it.

`told_on` says where a reply would reach the person, for the admin to see before answering
(D159): Telegram whenever they have it, whichever chat they reported from.
"""

import uuid
from dataclasses import dataclass
from typing import Literal

from sqlalchemy import ColumnElement, case, exists, select, update
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.content.report_tables import reports
from ava.content.tables import users
from ava.content.whatsapp_tables import whatsapp_accounts
from ava.reports.vocabulary import ReplyKey, ReportKind

MAX_REPLIES_PER_MESSAGE = 5  # as for entry fixes; the rest come with the message after

ToldOn = Literal["telegram", "whatsapp"]
"""The chat that brings a reply: at once on Telegram, or with their next WhatsApp message."""


@dataclass(frozen=True)
class DueReply:
    """The admin's reply to one of the person's reports."""

    reference: str  # how the person and the admin name the report (reports/reference.py)
    kind: ReportKind
    reply: ReplyKey
    reason: str | None  # what the admin typed (REASONED_REPLIES); None: fixed words only


@dataclass(frozen=True)
class OwedReplies:
    """The replies owed now, and their reports' ids, to mark them told once they were sent."""

    report_ids: list[uuid.UUID]
    replies: list[DueReply]


def told_on() -> ColumnElement[ToldOn | None]:
    """The chat a reply reaches a `users` row in; None with no chat connected. The same rule
    as answering (`inbox.py`): Telegram first, then WhatsApp's queue."""
    has_whatsapp = exists(
        select(whatsapp_accounts.c.user_id).where(whatsapp_accounts.c.user_id == users.c.user_id)
    )
    return case(
        (users.c.telegram_user_id.is_not(None), "telegram"), (has_whatsapp, "whatsapp"), else_=None
    )


async def owed_replies(connection: AsyncConnection, user_id: uuid.UUID) -> OwedReplies:
    """The oldest replies owed to this person."""
    rows = (
        await connection.execute(
            select(
                reports.c.report_id,
                reports.c.reference,
                reports.c.kind,
                reports.c.reply,
                reports.c.reason,
            )
            .where(reports.c.user_id == user_id, reports.c.whatsapp_due)
            .order_by(reports.c.replied_at)
            .limit(MAX_REPLIES_PER_MESSAGE)
        )
    ).all()
    replies = [
        DueReply(row.reference, ReportKind(row.kind), ReplyKey(row.reply), row.reason)
        for row in rows
    ]
    return OwedReplies([row.report_id for row in rows], replies)


async def mark_replies_told(
    connection: AsyncConnection, user_id: uuid.UUID, report_ids: list[uuid.UUID]
) -> None:
    """These replies reached the person; only their own reports are marked."""
    if not report_ids:
        return
    await connection.execute(
        update(reports)
        .where(reports.c.user_id == user_id, reports.c.report_id.in_(report_ids))
        .values(whatsapp_due=False)
    )
