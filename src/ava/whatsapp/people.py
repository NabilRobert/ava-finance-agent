"""What the WhatsApp service needs about a connected person (D71), and their daily summary
there (W6). Who a chat belongs to is `whatsapp_connect.find_chat_owner`.

A WhatsApp-only person (no Telegram) gets yesterday's summary with their first message of
the day. Someone with Telegram too keeps Telegram's timed summary, and WhatsApp doesn't
repeat it (W6).
"""

import uuid
from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.agreement.acceptance import has_accepted
from ava.content.account_tables import account_emails
from ava.content.tables import users
from ava.entries.daily_summary import DaySummary, summary_of
from ava.metadata.vocabulary import ApprovalStatus
from ava.parsing.amount import Currency
from ava.people.setup import TIME_ZONES, TimeZoneCode, is_zone_code
from ava.request.gates import is_pending_deletion
from ava.whatsapp.terms import has_current_terms


@dataclass(frozen=True)
class WhatsAppPerson:
    user_id: uuid.UUID
    status: str  # approved, pending or declined (D23)
    needs_agreement: bool  # a newer agreement is owed: shown and accepted in the chat
    # WhatsApp's clauses (D90) owed alone: their own notice, not "the agreement changed"
    needs_terms: bool
    language: str | None  # the one they chose, else Telegram's; English when unknown
    # Whether "web" can give them a sign-in link: Ava makes links only for people with
    # Telegram until email sign-in (api/signin.py), so advice to use the web is left out.
    has_web_link: bool
    has_email: bool  # a sign-in email (D92): with no link, "web" points to email sign-in
    is_deleting: bool  # their deletion waits out its 3 days; "undo" still keeps everything
    # Shown as "now: ..." when the chat's settings word changes them (D113).
    home_currency: Currency
    time_zone: TimeZoneCode | None  # its code; None for a zone the setup doesn't offer


async def whatsapp_person(connection: AsyncConnection, user_id: uuid.UUID) -> WhatsAppPerson:
    """What the WhatsApp service needs to know to answer this person."""
    row = (
        await connection.execute(
            select(
                users.c.approval_status,
                users.c.language,
                users.c.telegram_user_id,
                users.c.home_currency,
                users.c.time_zone,
            ).where(users.c.user_id == user_id)
        )
    ).one()
    return WhatsAppPerson(
        user_id,
        ApprovalStatus(row.approval_status).value,
        not await has_accepted(connection, user_id),
        not await has_current_terms(connection, user_id),
        row.language,
        row.telegram_user_id is not None,
        await _has_email(connection, user_id),
        await is_pending_deletion(connection, user_id),
        Currency(row.home_currency),
        _zone_code(row.time_zone),
    )


def _zone_code(zone: str) -> TimeZoneCode | None:
    """The setup's code for the IANA zone kept ("Asia/Tokyo" is JST); None for another."""
    for code, kept in TIME_ZONES.items():
        if kept == zone and is_zone_code(code):
            return code
    return None


async def _has_email(connection: AsyncConnection, user_id: uuid.UUID) -> bool:
    found = await connection.scalar(
        select(account_emails.c.user_id).where(account_emails.c.user_id == user_id)
    )
    return found is not None


async def first_message_summary(
    connection: AsyncConnection, user_id: uuid.UUID, now: datetime
) -> DaySummary | None:
    """Yesterday's summary, once, for a WhatsApp-only person who wants it; None otherwise,
    and none for a day before they joined (someone who signed up in the chat today). The
    service sends it and marks it sent, as the bot does with Telegram's."""
    person = (
        await connection.execute(
            select(
                users.c.user_id,
                users.c.telegram_user_id,
                users.c.language,
                users.c.time_zone,
                users.c.summary_time,
                users.c.summary_sent_for,
                users.c.created_at,
            ).where(
                users.c.user_id == user_id,
                users.c.approval_status == ApprovalStatus.APPROVED,
                users.c.summary_enabled,
                users.c.telegram_user_id.is_(None),
                users.c.frozen_at.is_(None),  # no summary while frozen (D102)
            )
        )
    ).first()
    if person is None or await is_pending_deletion(connection, user_id):
        return None
    zone = ZoneInfo(person.time_zone)
    yesterday = now.astimezone(zone).date() - timedelta(days=1)
    if person.created_at.astimezone(zone).date() > yesterday:
        return None
    if person.summary_sent_for is not None and person.summary_sent_for >= yesterday:
        return None
    if not await has_accepted(connection, user_id):
        return None
    return replace(await summary_of(connection, person, yesterday), is_today=False)
