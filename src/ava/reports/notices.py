"""Fixed replies owed to someone whose only chat is WhatsApp (D98, after D89).

Yosan never starts a WhatsApp chat, so a reply the bot would send on Telegram waits as
`reports.whatsapp_due` and comes with the person's next message, beside the admin's entry
fixes (`ava/whatsapp/notices.py`). The mark is cleared as the replies are handed over: a
send that then fails loses the reply, which beats telling it twice.
"""

import uuid
from dataclasses import dataclass

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.content.report_tables import reports
from ava.reports.vocabulary import ReplyKey, ReportKind

MAX_REPLIES_PER_MESSAGE = 5  # as for entry fixes; the rest come with the message after


@dataclass(frozen=True)
class DueReply:
    """A fixed reply to one of the person's reports."""

    kind: ReportKind
    reply: ReplyKey


async def take_due_replies(connection: AsyncConnection, user_id: uuid.UUID) -> list[DueReply]:
    """The oldest replies owed to this person, now marked told."""
    rows = (
        await connection.execute(
            select(reports.c.report_id, reports.c.kind, reports.c.reply)
            .where(reports.c.user_id == user_id, reports.c.whatsapp_due)
            .order_by(reports.c.replied_at)
            .limit(MAX_REPLIES_PER_MESSAGE)
        )
    ).all()
    if not rows:
        return []
    told = [row.report_id for row in rows]
    await connection.execute(
        update(reports).where(reports.c.report_id.in_(told)).values(whatsapp_due=False)
    )
    return [DueReply(ReportKind(row.kind), ReplyKey(row.reply)) for row in rows]
