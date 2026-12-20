"""After a claim: "YA" connects the chat, and the web can disconnect it (D71, W3).

WhatsApp can also be a web sign-up's first chat (D86): an email account waits, pending,
until it connects a chat (D78), so a pending person who has accepted the agreement may get
a code, and their "YA" lets them in, as Telegram's connect does. The answer says whether
the person was just let in, with the account masked, so the admin can be told (D23).
A declined account is refused at every step.

The claim itself, the masked question and the one-phone rules are in whatsapp_connect.py.
"""

import uuid
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import delete, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.agreement.acceptance import accepted_required_version
from ava.content.account_tables import account_emails
from ava.content.tables import users
from ava.content.whatsapp_tables import whatsapp_accounts, whatsapp_connect_codes
from ava.gates import not_pending
from ava.metadata.vocabulary import ApprovalStatus, OwnerKind
from ava.whatsapp_connect import masked_account, owner_of

# Who a "YA" may connect: someone already in, or a web sign-up waiting for a chat (D86).
WAITING_OR_IN = frozenset({ApprovalStatus.APPROVED, ApprovalStatus.PENDING})


@dataclass(frozen=True)
class Confirmed:
    user_id: uuid.UUID
    is_newcomer: bool  # a web sign-up this "YA" let in (D86)
    account: str  # masked, for the admin's notice when is_newcomer


async def is_signing_up(connection: AsyncConnection, user_id: uuid.UUID) -> bool:
    """A web sign-up waiting for its first chat: pending, the agreement accepted, and no
    deletion waiting. Such a person may get a code though the usual gate refuses them."""
    status = await connection.scalar(
        select(users.c.approval_status).where(
            users.c.user_id == user_id,
            accepted_required_version(users.c.user_id),
            not_pending(OwnerKind.USER, user_id),
        )
    )
    return status == ApprovalStatus.PENDING


async def confirm_connect(
    connection: AsyncConnection, whatsapp_id: str, now: datetime
) -> Confirmed | None:
    """The chat answered "YA": connects it and lets a pending sign-up in. None when it holds
    no live code, the account was declined meanwhile, or the chat is someone else's."""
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
    if used is None:
        return None
    status = await _status(connection, used.user_id)
    if status not in WAITING_OR_IN:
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
    if status == ApprovalStatus.APPROVED:
        return Confirmed(used.user_id, is_newcomer=False, account="")
    await connection.execute(
        update(users)
        .where(users.c.user_id == used.user_id)
        .values(approval_status=ApprovalStatus.APPROVED)
    )
    return Confirmed(used.user_id, is_newcomer=True, account=await _shown(connection, used.user_id))


async def _status(connection: AsyncConnection, user_id: uuid.UUID) -> str | None:
    return await connection.scalar(
        select(users.c.approval_status).where(users.c.user_id == user_id)
    )


async def _shown(connection: AsyncConnection, user_id: uuid.UUID) -> str:
    """The account as the connect question showed it: masked."""
    found = (
        await connection.execute(
            select(users.c.display_name, users.c.username, account_emails.c.email)
            .outerjoin(account_emails, account_emails.c.user_id == users.c.user_id)
            .where(users.c.user_id == user_id)
        )
    ).one()
    return masked_account(found.display_name, found.username, found.email)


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
