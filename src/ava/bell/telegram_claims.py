"""Claiming an announcement's Telegram message before the bot sends it (D142).

The bot claims a person's row first, which marks it sent, then sends. If Yosan can't be
reached after a send, the row is already marked, so the next round doesn't send it again:
at most one message each, as plans/plan_emails.py does for email. After the send the bot
says how it went only when the claim was wrong:
- `mark_gone`: Telegram can't reach them for good, so the row counts as gone, not sent;
- `give_back`: Telegram refused it (busy), so it surely didn't go and waits again.
A send whose fate is unknown (the network dropped) keeps its claim: they still have it in
the bell, and a second copy would be worse than none.
"""

import uuid
from datetime import datetime

from sqlalchemy import ColumnElement, and_, update
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.bell.deliveries import is_live
from ava.bell.owed import is_owed
from ava.bell.vocabulary import ChatChannel, DeliveryOutcome
from ava.content.bell_tables import announcement_deliveries, announcements
from ava.content.tables import users


def _row(announcement_id: uuid.UUID, user_id: uuid.UUID) -> ColumnElement[bool]:
    return and_(
        announcement_deliveries.c.announcement_id == announcement_id,
        announcement_deliveries.c.user_id == user_id,
        announcement_deliveries.c.channel == ChatChannel.TELEGRAM.value,
    )


async def claim(
    connection: AsyncConnection, announcement_id: uuid.UUID, user_id: uuid.UUID, now: datetime
) -> bool:
    """Marks the row sent if it still waits and is still owed (the announcement live, the
    person not frozen, blocked or deleting); False: don't send it."""
    claimed = await connection.execute(
        update(announcement_deliveries)
        .where(
            _row(announcement_id, user_id),
            announcement_deliveries.c.told_at.is_(None),
            announcements.c.announcement_id == announcement_deliveries.c.announcement_id,
            users.c.user_id == announcement_deliveries.c.user_id,
            users.c.telegram_user_id.is_not(None),
            is_live(now),
            is_owed(),
        )
        .values(told_at=now, outcome=DeliveryOutcome.SENT.value)
    )
    return claimed.rowcount == 1


async def mark_gone(
    connection: AsyncConnection, announcement_id: uuid.UUID, user_id: uuid.UUID
) -> bool:
    """A claimed row whose chat is gone for good; False if it wasn't claimed."""
    marked = await connection.execute(
        update(announcement_deliveries)
        .where(
            _row(announcement_id, user_id),
            announcement_deliveries.c.outcome == DeliveryOutcome.SENT.value,
        )
        .values(outcome=DeliveryOutcome.GONE.value)
    )
    return marked.rowcount == 1


async def give_back(
    connection: AsyncConnection, announcement_id: uuid.UUID, user_id: uuid.UUID
) -> bool:
    """A claimed row Telegram refused: waiting again for the next round."""
    returned = await connection.execute(
        update(announcement_deliveries)
        .where(
            _row(announcement_id, user_id),
            announcement_deliveries.c.outcome == DeliveryOutcome.SENT.value,
        )
        .values(told_at=None, outcome=None)
    )
    return returned.rowcount == 1
