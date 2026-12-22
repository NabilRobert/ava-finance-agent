"""WhatsApp as a web sign-up's first chat (D87), behind WEB_SIGNUP_ON (D94).

An email sign-up waits, pending, until it connects a chat (D78). Telegram lets it in from
"Connect Telegram"; with the switch on, WhatsApp can too: the pending person gets a connect
code like anyone else, and the chat's "YA" connects it and lets the account in, in the
same transaction. Only someone who is plainly a waiting web sign-up qualifies: pending, an
email, no Telegram, the agreement accepted, and no deletion waiting. A declined (blocked)
account is never pending, so it never qualifies. With the switch off, none of this is
reachable: a pending person is refused a code, and a "YA" never lets anyone in.

Once in, the person is WhatsApp-only, so notices reach them with their next reply (D89),
and the clean-up of unconnected sign-ups leaves them alone (deletion/unconnected.py).
"""

import uuid

from sqlalchemy import exists, select, update
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.agreement.acceptance import accepted_required_version
from ava.content.account_tables import account_emails
from ava.content.tables import users
from ava.metadata.vocabulary import ApprovalStatus, OwnerKind
from ava.request.gates import not_pending


async def is_waiting_for_first_chat(connection: AsyncConnection, user_id: uuid.UUID) -> bool:
    """A web sign-up waiting for its first chat: pending, an email and no Telegram, the
    agreement accepted, no deletion waiting."""
    has_email = exists(select(account_emails.c.user_id).where(account_emails.c.user_id == user_id))
    found = await connection.scalar(
        select(users.c.user_id).where(
            users.c.user_id == user_id,
            users.c.approval_status == ApprovalStatus.PENDING,
            users.c.telegram_user_id.is_(None),
            has_email,
            accepted_required_version(users.c.user_id),
            not_pending(OwnerKind.USER, user_id),
        )
    )
    return found is not None


async def let_in(connection: AsyncConnection, user_id: uuid.UUID) -> None:
    """The first chat is connected: the pending account is approved, as Telegram's connect
    approves it (D78). Only a pending row changes, so a block made meanwhile stays."""
    await connection.execute(
        update(users)
        .where(users.c.user_id == user_id, users.c.approval_status == ApprovalStatus.PENDING)
        .values(approval_status=ApprovalStatus.APPROVED)
    )
