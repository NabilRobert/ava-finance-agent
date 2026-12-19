"""The person behind a WhatsApp chat (D71), and their daily summary there (W6).

People are keyed on WhatsApp's LID. When WAHA doesn't know a LID at first contact, a person
is connected as `<number>@c.us`; once WAHA learns the LID, their messages arrive as it and
would match nobody. The LID then takes that row's place: the move hands the account to
whoever holds the number at that moment, which is also what connecting by number meant. A
person already on a LID is never moved, so a recycled number reaches nothing.

Adapted from the finance tracker (financed-the-tracker,
migrations/versions/0005_move_to_lid.py at f9482b5): the same move and the same second
look after a concurrent move, in Python, since the table here is outside row security.

A WhatsApp-only person (no Telegram) gets yesterday's summary with their first message of
the day. Someone with Telegram too keeps Telegram's timed summary, and WhatsApp doesn't
repeat it (W6).
"""

import uuid
from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.agreement.acceptance import has_accepted
from ava.content.tables import users
from ava.content.whatsapp_tables import whatsapp_accounts
from ava.daily_summary import DaySummary, summary_of
from ava.gates import is_pending_deletion
from ava.metadata.vocabulary import ApprovalStatus
from ava.whatsapp_connect import WhatsAppChat

PHONE_SUFFIX = "@c.us"
_SUMMARY_COLUMNS: tuple[Any, ...] = (
    users.c.user_id,
    users.c.telegram_user_id,
    users.c.language,
    users.c.time_zone,
    users.c.summary_time,
    users.c.summary_sent_for,
)


@dataclass(frozen=True)
class WhatsAppPerson:
    user_id: uuid.UUID
    status: str  # approved, pending or declined (D23)
    needs_agreement: bool  # a newer agreement is owed: accepted on the web or Telegram
    language: str | None  # the one they chose, else Telegram's; English when unknown


async def find_chat_owner(connection: AsyncConnection, chat: WhatsAppChat) -> uuid.UUID | None:
    """The person connected to this chat, moving a number-keyed person onto their LID."""
    found = await _owner_of(connection, chat.whatsapp_id)
    if found is not None:
        if chat.phone is not None:
            await _keep_phone(connection, found, chat.phone)
        return found
    if chat.phone is None:
        return None  # no number to match a number-keyed person by
    number_id = f"{chat.phone}{PHONE_SUFFIX}"
    moved = await connection.scalar(
        update(whatsapp_accounts)
        .where(whatsapp_accounts.c.whatsapp_id == number_id)
        .values(whatsapp_id=chat.whatsapp_id, phone=chat.phone)
        .returning(whatsapp_accounts.c.user_id)
    )
    # A second message that waited on another's move finds the row already on the LID, so
    # the move matched nothing. Look again: this statement sees it.
    return moved or await _owner_of(connection, chat.whatsapp_id)


async def _owner_of(connection: AsyncConnection, whatsapp_id: str) -> uuid.UUID | None:
    return await connection.scalar(
        select(whatsapp_accounts.c.user_id).where(whatsapp_accounts.c.whatsapp_id == whatsapp_id)
    )


async def _keep_phone(connection: AsyncConnection, user_id: uuid.UUID, phone: str) -> None:
    await connection.execute(
        update(whatsapp_accounts)
        .where(
            whatsapp_accounts.c.user_id == user_id,
            whatsapp_accounts.c.phone.is_distinct_from(phone),
        )
        .values(phone=phone)
    )


async def whatsapp_person(connection: AsyncConnection, user_id: uuid.UUID) -> WhatsAppPerson:
    """What the WhatsApp service needs to know to answer this person."""
    row = (
        await connection.execute(
            select(users.c.approval_status, users.c.language).where(users.c.user_id == user_id)
        )
    ).one()
    return WhatsAppPerson(
        user_id,
        ApprovalStatus(row.approval_status).value,
        not await has_accepted(connection, user_id),
        row.language,
    )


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
