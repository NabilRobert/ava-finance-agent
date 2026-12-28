"""Notices for someone whose only chat is WhatsApp, told with their next reply (D89, W1).

Yosan never starts a WhatsApp chat, so what the bot would push on Telegram waits for the
person's next message instead, as yesterday's summary does (W6). The admin's entry fixes
are here; the others wait beside what they tell of: a report's reply
(ava/reports/), a password change and a web sign-in (ava/signin/), a pause
(ava/people/freeze_notices.py) and changed terms (ava/agreement/).

A fix waits as `entry_fixes.whatsapp_due`. Only a personal entry's fix is marked: a
business's entries are read in the business's scope, and a WhatsApp-only person can't be
in a business. The details are read from the fix itself, under row security, and the mark
is cleared only once the service says the reply went (bug 139): a crash between the two
tells a fix twice, which beats losing it.
"""

import uuid
from dataclasses import dataclass
from typing import TypedDict

from sqlalchemy import exists, select, update
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.content.fix_tables import entry_fixes
from ava.content.tables import ledger_entries, users
from ava.content.whatsapp_tables import whatsapp_accounts
from ava.database.owner_scope import owner_for, scope_to

# A reply carries at most this many; the rest come with the message after.
MAX_FIXES_PER_REPLY = 5


class FieldChange(TypedDict):
    """One fixed field's value before and after, as `entry_fixes.changes` keeps it."""

    before: str | int | None  # None: the field was empty before the fix
    after: str | int | None  # None: the fix emptied the field


class DueFix(TypedDict):
    """An admin's fix owed to the person, named as its entry is."""

    transaction_name: str
    currency: str
    changes: dict[str, FieldChange]  # by field name: category, amount_minor, ...


@dataclass(frozen=True)
class OwedFixes:
    """The fixes owed now, and their ids, to mark them told once they were sent."""

    fix_ids: list[uuid.UUID]
    fixes: list[DueFix]


async def has_telegram(connection: AsyncConnection, user_id: uuid.UUID) -> bool:
    found = await connection.scalar(
        select(exists().where(users.c.user_id == user_id, users.c.telegram_user_id.is_not(None)))
    )
    return bool(found)


async def has_whatsapp(connection: AsyncConnection, user_id: uuid.UUID) -> bool:
    """A WhatsApp chat is connected, beside Telegram or not."""
    found = await connection.scalar(select(exists().where(whatsapp_accounts.c.user_id == user_id)))
    return bool(found)


async def is_whatsapp_only(connection: AsyncConnection, user_id: uuid.UUID) -> bool:
    """No Telegram, and a WhatsApp chat: the person the bot can't tell."""
    has_whatsapp = exists(
        select(whatsapp_accounts.c.user_id).where(whatsapp_accounts.c.user_id == user_id)
    )
    found = await connection.scalar(
        select(users.c.user_id).where(
            users.c.user_id == user_id, users.c.telegram_user_id.is_(None), has_whatsapp
        )
    )
    return found is not None


async def owed_fixes(connection: AsyncConnection, user_id: uuid.UUID) -> OwedFixes:
    """The oldest fixes owed to this person, each with its entry's name and currency."""
    await scope_to(connection, owner_for(user_id, None), user_id)
    rows = (
        await connection.execute(
            select(
                entry_fixes.c.fix_id,
                entry_fixes.c.changes,
                ledger_entries.c.transaction_name,
                ledger_entries.c.currency,
            )
            .join(ledger_entries, ledger_entries.c.entry_id == entry_fixes.c.entry_id)
            .where(
                entry_fixes.c.user_id == user_id,
                entry_fixes.c.business_id.is_(None),
                entry_fixes.c.whatsapp_due,
            )
            .order_by(entry_fixes.c.fixed_at)
            .limit(MAX_FIXES_PER_REPLY)
        )
    ).all()
    fixes = [
        DueFix(transaction_name=row.transaction_name, currency=row.currency, changes=row.changes)
        for row in rows
    ]
    return OwedFixes([row.fix_id for row in rows], fixes)


async def mark_fixes_told(
    connection: AsyncConnection, user_id: uuid.UUID, fix_ids: list[uuid.UUID]
) -> None:
    """These fixes reached the person; only their own are marked."""
    if not fix_ids:
        return
    await scope_to(connection, owner_for(user_id, None), user_id)
    await connection.execute(
        update(entry_fixes)
        .where(entry_fixes.c.user_id == user_id, entry_fixes.c.fix_id.in_(fix_ids))
        .values(whatsapp_due=False)
    )
