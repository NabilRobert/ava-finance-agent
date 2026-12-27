"""Moving an account to another WhatsApp, which the WhatsApp connected now has to send for
(bug 138, D118).

Someone with no Telegram hears of every sign-in, password change and pause on WhatsApp, and
answers "bukan saya" there. A web session alone (perhaps someone else's) could make a
connect code and send it from another phone, which then took the account's place, so the
owner stopped hearing of the intruder. So when such an account already has a WhatsApp:

1. The new chat sends "HUBUNGKAN <code>" and "YA" as ever (connect.py, confirm.py), but its
   "YA" only holds the move (`move_held_at`), and it is told to send the same code from the
   WhatsApp connected now.
2. That WhatsApp sends "HUBUNGKAN <code>" within the code's minutes (`finish_move`). Only
   then does the new chat take its place: the new chat alone never completes a move.

Nothing else moves such an account: the web refuses to disconnect a person's only chat
(confirm.py: disconnect), so "disconnect, then connect" is no way round. Someone who lost
the old phone asks the operator. Someone with Telegram connects at the "YA" as before, and
is told there at once of every WhatsApp connected or replaced, with a "Not me" that
disconnects it (bug 138d: owner_telegram.py). An account's first WhatsApp connects at the
"YA" too. An account with a WhatsApp gets no Telegram (bug 138c: signin/chat_connect.py).

Both steps are kept in the database, so a restart between them changes nothing. A new code
drops a waiting move (connect.py: create_connect_code).
"""

import uuid
from datetime import datetime

from sqlalchemy import delete, exists, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.content.tables import users
from ava.content.whatsapp_tables import whatsapp_accounts, whatsapp_connect_codes
from ava.metadata.vocabulary import ApprovalStatus, OwnerKind
from ava.request.gates import not_pending
from ava.whatsapp.connect import WhatsAppChat, code_hash_of, is_on_another_account
from ava.whatsapp.terms import NOTICE_VERSION, accept_whatsapp_terms


async def needs_old_chat(
    connection: AsyncConnection, user_id: uuid.UUID, chat: WhatsAppChat
) -> bool:
    """Whether connecting `chat` would replace another WhatsApp on an account with no
    Telegram, so the WhatsApp connected now has to send for it."""
    connected = await connection.scalar(
        select(whatsapp_accounts.c.whatsapp_id)
        .join(users, users.c.user_id == whatsapp_accounts.c.user_id)
        .where(whatsapp_accounts.c.user_id == user_id, users.c.telegram_user_id.is_(None))
    )
    return connected is not None and connected != chat.whatsapp_id


async def hold_move(connection: AsyncConnection, user_id: uuid.UUID, now: datetime) -> None:
    """The claiming chat said "YA": its code now waits for the WhatsApp connected now."""
    await connection.execute(
        update(whatsapp_connect_codes)
        .where(whatsapp_connect_codes.c.user_id == user_id)
        .values(move_held_at=now)
    )


async def is_move_waiting(connection: AsyncConnection, user_id: uuid.UUID, now: datetime) -> bool:
    """Whether this person's live code holds a move, for the web's "send it from the WhatsApp
    connected now"."""
    waiting = exists().where(
        whatsapp_connect_codes.c.user_id == user_id,
        whatsapp_connect_codes.c.move_held_at.is_not(None),
        whatsapp_connect_codes.c.expires_at > now,
    )
    return bool(await connection.scalar(select(waiting)))


async def finish_move(
    connection: AsyncConnection, master_key: bytes, code: str, chat: WhatsAppChat, now: datetime
) -> uuid.UUID | None:
    """`chat` sent a code: when it is the WhatsApp of the account whose move that code holds,
    the claiming chat takes its place. The account moved; None when no move waits on this
    code for this chat, or the move may no longer happen (the code is then used up)."""
    held = (
        await connection.execute(
            select(
                whatsapp_connect_codes.c.user_id,
                whatsapp_connect_codes.c.claimed_by,
                whatsapp_connect_codes.c.claimed_notice_version,
            )
            .join(
                whatsapp_accounts,
                whatsapp_accounts.c.user_id == whatsapp_connect_codes.c.user_id,
            )
            .where(
                whatsapp_connect_codes.c.code_hash == code_hash_of(master_key, code),
                whatsapp_connect_codes.c.expires_at > now,
                whatsapp_connect_codes.c.move_held_at.is_not(None),
                whatsapp_connect_codes.c.claimed_by.is_not(None),
                whatsapp_accounts.c.whatsapp_id == chat.whatsapp_id,
            )
            .with_for_update(of=whatsapp_connect_codes)
        )
    ).first()
    if held is None:
        return None
    await connection.execute(
        delete(whatsapp_connect_codes).where(whatsapp_connect_codes.c.user_id == held.user_id)
    )
    new_chat = WhatsAppChat(held.claimed_by, None)  # its phone is kept at its next message
    if held.claimed_notice_version != NOTICE_VERSION:
        return None  # the clauses its "YA" accepted changed since
    if not await _may_move(connection, held.user_id, new_chat):
        return None
    await connect_chat(connection, held.user_id, new_chat, now)
    return held.user_id


async def _may_move(
    connection: AsyncConnection, user_id: uuid.UUID, new_chat: WhatsAppChat
) -> bool:
    """The account is still approved, isn't being deleted, and the new chat joined no other
    account while the move waited."""
    is_open = await connection.scalar(
        select(users.c.user_id).where(
            users.c.user_id == user_id,
            users.c.approval_status == ApprovalStatus.APPROVED,
            not_pending(OwnerKind.USER, users.c.user_id),
        )
    )
    return is_open is not None and not await is_on_another_account(connection, new_chat, user_id)


async def connect_chat(
    connection: AsyncConnection, user_id: uuid.UUID, chat: WhatsAppChat, now: datetime
) -> None:
    """Makes `chat` the person's WhatsApp, replacing any older one, and records WhatsApp's
    clauses as accepted: the "YA" that asked them, or the move it held."""
    values = {"whatsapp_id": chat.whatsapp_id, "phone": chat.phone, "connected_at": now}
    statement = insert(whatsapp_accounts).values(user_id=user_id, **values)
    await connection.execute(
        statement.on_conflict_do_update(index_elements=["user_id"], set_=values)
    )
    await accept_whatsapp_terms(connection, user_id, NOTICE_VERSION, now)
