"""After a claim: "YA" connects the chat, and the web can disconnect it (D71, W3).

The claim itself, the masked question and the one-phone rules are in whatsapp_connect.py.
"""

import uuid
from datetime import datetime

from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.content.tables import users
from ava.content.whatsapp_tables import whatsapp_accounts, whatsapp_connect_codes
from ava.metadata.vocabulary import ApprovalStatus
from ava.whatsapp_connect import owner_of


async def confirm_connect(
    connection: AsyncConnection, whatsapp_id: str, now: datetime
) -> uuid.UUID | None:
    """The chat answered "YA": connects it, and returns whose account it joined. None when it
    holds no live code, the account isn't approved any more, or the chat is someone else's."""
    used = (
        await connection.execute(
            delete(whatsapp_connect_codes)
            .where(
                whatsapp_connect_codes.c.claimed_by == whatsapp_id,
                whatsapp_connect_codes.c.expires_at > now,
            )
            .returning(whatsapp_connect_codes.c.user_id, whatsapp_connect_codes.c.claimed_phone)
        )
    ).first()
    if used is None or not await _is_approved(connection, used.user_id):
        return None
    owner = await owner_of(connection, whatsapp_id)
    if owner is not None and owner != used.user_id:
        return None
    values = {"whatsapp_id": whatsapp_id, "phone": used.claimed_phone, "connected_at": now}
    statement = insert(whatsapp_accounts).values(user_id=used.user_id, **values)
    # Connecting again (a new phone, a new LID) replaces the person's older WhatsApp.
    await connection.execute(
        statement.on_conflict_do_update(index_elements=["user_id"], set_=values)
    )
    return used.user_id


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
