"""Who an announcement's chat message goes to, and on which chat (D142).

Owed: let in (blocked people are "declined"), has accepted an agreement (any version: on a
launch day that asks everyone to accept again, almost nobody has yet, and they must still
hear of it), not in the deletion grace period, and not frozen, by the admin's Freeze or for
not paying (D160). Checked when it is queued and again when it is sent, so someone frozen or
deleting since hears nothing. The bell still lists it for them.

One chat per person (D118): Telegram when they have it, otherwise WhatsApp, with their next
reply. Someone with neither chat has the bell only.
"""

import uuid
from datetime import date, datetime

from sqlalchemy import ColumnElement, and_, case, exists, select
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.content.agreement_tables import agreement_acceptances
from ava.content.tables import users
from ava.content.whatsapp_tables import whatsapp_accounts
from ava.metadata.vocabulary import ApprovalStatus, OwnerKind
from ava.people.freezing import not_frozen
from ava.plans.plan_on import is_frozen_for_not_paying
from ava.request.gates import not_pending


def is_owed() -> ColumnElement[bool]:
    """All of the above but the freeze for not paying: that one is worked out from the
    person's plan, so `frozen_for_not_paying` or `is_frozen_for_not_paying` says it."""
    has_accepted = exists().where(agreement_acceptances.c.user_id == users.c.user_id)
    return and_(
        users.c.approval_status == ApprovalStatus.APPROVED,
        has_accepted,
        not_pending(OwnerKind.USER, users.c.user_id),
        not_frozen(users.c.user_id),
    )


def has_whatsapp() -> ColumnElement[bool]:
    return exists().where(whatsapp_accounts.c.user_id == users.c.user_id)


def chat_channel() -> ColumnElement[str | None]:
    """'telegram', 'whatsapp', or null for someone with neither chat."""
    return case(
        (users.c.telegram_user_id.is_not(None), "telegram"),
        (has_whatsapp(), "whatsapp"),
        else_=None,
    )


def owed_on_a_chat() -> ColumnElement[bool]:
    return and_(is_owed(), chat_channel().is_not(None))


async def frozen_for_not_paying(
    connection: AsyncConnection, now: datetime, starts_on: date | None
) -> list[uuid.UUID]:
    """Those `is_owed` lets through who are frozen for not paying, to leave out. `starts_on`
    is the plans' start (AVA_PLANS_START_ON); None: plans off. Reads each person's plan (a few
    small queries each), so only the admin's preview and publishing ask for everyone."""
    if starts_on is None:
        return []
    owed_people = select(users.c.user_id).where(is_owed(), users.c.is_test_user.is_(False))
    frozen: list[uuid.UUID] = []
    for user_id in await connection.scalars(owed_people):
        if await is_frozen_for_not_paying(connection, user_id, now, starts_on):
            frozen.append(user_id)
    return frozen
