"""What the WhatsApp service needs about a connected person (D71), and their daily summary
there (W6). Who a chat belongs to is `whatsapp_connect.find_chat_owner`.

A WhatsApp-only person (no Telegram) gets yesterday's summary with their first message of
the day. Someone with Telegram too keeps Telegram's timed summary, and WhatsApp doesn't
repeat it (W6).
"""

import uuid
from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from enum import StrEnum
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import exists, select
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.agreement.acceptance import has_accepted
from ava.content.account_tables import account_emails
from ava.content.tables import users
from ava.daily_summary import DaySummary, summary_of
from ava.gates import is_pending_deletion
from ava.metadata.vocabulary import ApprovalStatus

_SUMMARY_COLUMNS: tuple[Any, ...] = (
    users.c.user_id,
    users.c.telegram_user_id,
    users.c.language,
    users.c.time_zone,
    users.c.summary_time,
    users.c.summary_sent_for,
)


class WebWay(StrEnum):
    """How the "web" word can sign this person in (D87). Ava makes one-time links only for
    people with Telegram (api_signin.py); an account with a verified email signs in on the
    web's own email page instead; someone with neither has no way yet."""

    LINK = "link"
    EMAIL = "email"
    NONE = "none"


@dataclass(frozen=True)
class WhatsAppPerson:
    user_id: uuid.UUID
    status: str  # approved, pending or declined (D23)
    needs_agreement: bool  # a newer agreement is owed: accepted on the web or Telegram
    language: str | None  # the one they chose, else Telegram's; English when unknown
    web_way: WebWay  # advice to use the web is left out when there is no way (bug 62)


async def whatsapp_person(connection: AsyncConnection, user_id: uuid.UUID) -> WhatsAppPerson:
    """What the WhatsApp service needs to know to answer this person."""
    row = (
        await connection.execute(
            select(
                users.c.approval_status,
                users.c.language,
                users.c.telegram_user_id,
                exists().where(account_emails.c.user_id == users.c.user_id).label("has_email"),
            ).where(users.c.user_id == user_id)
        )
    ).one()
    return WhatsAppPerson(
        user_id,
        ApprovalStatus(row.approval_status).value,
        not await has_accepted(connection, user_id),
        row.language,
        _web_way(has_telegram=row.telegram_user_id is not None, has_email=row.has_email),
    )


def _web_way(has_telegram: bool, has_email: bool) -> WebWay:
    if has_telegram:
        return WebWay.LINK  # a link is quicker than typing an email, so it comes first
    if has_email:
        return WebWay.EMAIL
    return WebWay.NONE


async def first_message_summary(
    connection: AsyncConnection, user_id: uuid.UUID, now: datetime
) -> DaySummary | None:
    """Yesterday's summary, once, for a WhatsApp-only person who wants it; None otherwise.
    The service sends it and marks it sent, as the bot does with Telegram's."""
    person = (
        await connection.execute(
            select(*_SUMMARY_COLUMNS).where(
                users.c.user_id == user_id,
                users.c.approval_status == ApprovalStatus.APPROVED,
                users.c.summary_enabled,
                users.c.telegram_user_id.is_(None),
            )
        )
    ).first()
    if person is None or await is_pending_deletion(connection, user_id):
        return None
    yesterday = now.astimezone(ZoneInfo(person.time_zone)).date() - timedelta(days=1)
    if person.summary_sent_for is not None and person.summary_sent_for >= yesterday:
        return None
    if not await has_accepted(connection, user_id):
        return None
    return replace(await summary_of(connection, person, yesterday), is_today=False)
