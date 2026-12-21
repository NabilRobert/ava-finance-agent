"""After a claim: "YA" connects the chat, and the web or the bot can disconnect it (D71, W3).

The code, the claim, the masked question and the one-phone rules are in connect.py.
"""

import uuid
from datetime import datetime

from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.content.tables import users
from ava.content.whatsapp_tables import whatsapp_accounts, whatsapp_connect_codes
from ava.metadata.vocabulary import ApprovalStatus
from ava.whatsapp.connect import WhatsAppChat, is_on_another_account, owner_of
from ava.whatsapp.terms import NOTICE_VERSION, accept_whatsapp_terms


async def confirm_connect(
    connection: AsyncConnection, chat: WhatsAppChat, now: datetime
) -> uuid.UUID | None:
    """The chat answered "YA": accepts WhatsApp's clauses, connects it, and returns whose
    account it joined. None when it holds no live code, the clauses changed since the
    question, the account isn't approved any more, or the chat or its phone is someone
    else's."""
    used = (
        await connection.execute(
            delete(whatsapp_connect_codes)
            .where(
                whatsapp_connect_codes.c.claimed_by == chat.whatsapp_id,
                whatsapp_connect_codes.c.expires_at > now,
            )
            .returning(
                whatsapp_connect_codes.c.user_id, whatsapp_connect_codes.c.claimed_notice_version
            )
        )
    ).first()
    if used is None or used.claimed_notice_version != NOTICE_VERSION:
        return None
    if not await _may_join(connection, chat, used.user_id):
        return None
    values = {"whatsapp_id": chat.whatsapp_id, "phone": chat.phone, "connected_at": now}
    statement = insert(whatsapp_accounts).values(user_id=used.user_id, **values)
    # Connecting again (a new phone, a new LID) replaces the person's older WhatsApp.
    await connection.execute(
        statement.on_conflict_do_update(index_elements=["user_id"], set_=values)
    )
    await accept_whatsapp_terms(connection, used.user_id, NOTICE_VERSION, now)
    return used.user_id


async def _may_join(connection: AsyncConnection, chat: WhatsAppChat, user_id: uuid.UUID) -> bool:
    """The account is still approved, and neither the chat nor its phone is another's. The
    claim checked the phone too, but kept it nowhere, so "YA" checks again (bug 59b)."""
    if not await _is_approved(connection, user_id):
        return False
    owner = await owner_of(connection, chat.whatsapp_id)
    if owner is not None and owner != user_id:
        return False
    return not await is_on_another_account(connection, chat, user_id)


async def _is_approved(connection: AsyncConnection, user_id: uuid.UUID) -> bool:
    status = await connection.scalar(
        select(users.c.approval_status).where(users.c.user_id == user_id)
    )
    return status == ApprovalStatus.APPROVED


async def disconnect(connection: AsyncConnection, user_id: uuid.UUID) -> bool:
    """Forgets the person's WhatsApp, the number with it. False when none was connected."""
    await connection.execute(
        delete(whatsapp_connect_codes).where(whatsapp_connect_codes.c.user_id == user_id)
    )
    removed = await connection.execute(
        delete(whatsapp_accounts).where(whatsapp_accounts.c.user_id == user_id)
    )
    return removed.rowcount > 0


async def connected_at(connection: AsyncConnection, user_id: uuid.UUID) -> datetime | None:
    """When the person's WhatsApp was connected; None when it isn't."""
    return await connection.scalar(
        select(whatsapp_accounts.c.connected_at).where(whatsapp_accounts.c.user_id == user_id)
    )
