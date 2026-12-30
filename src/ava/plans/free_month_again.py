"""The admin lets someone the free-month list caught wrongly have their free month (D161).

The admin types one identifier, read as the blocked list reads it
(deletion/blocked_list.py: candidates). Its fingerprint goes, which helps the next sign-up.
Someone who already has an account had their month cut when they signed up
(plans/free_month_list.py), so that is undone too: the month ends a full month from its first
day again. All of that account's identifiers leave the list together, or connecting another
chat later would cut the month once more.

Without an account only what was typed can be found: a fingerprint doesn't say whose it is, so
nothing links it to the person's other identifiers.
"""

import uuid
from collections.abc import Collection
from dataclasses import dataclass
from enum import StrEnum
from typing import Final

from sqlalchemy import String, cast, delete, exists, func, select, union, update
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.content.account_tables import account_emails
from ava.content.blocked_tables import free_month_fingerprints
from ava.content.plan_tables import paid_periods
from ava.content.tables import users
from ava.content.whatsapp_tables import whatsapp_accounts
from ava.deletion.blocked_list import (
    Identifier,
    IdentifierKind,
    candidates,
    fingerprint,
    identifiers_of,
    normalised,
)
from ava.payments.requests import take_turn
from ava.plans.free_month_list import free_month_list_key


class AccountOutcome(StrEnum):
    """What happened to the account the typed identifier belongs to."""

    NONE = "none"  # no account has it: only the list changed
    UNCHANGED = "unchanged"  # its free month was never cut
    PAID = "paid"  # it has paid days, which stay as they are, and so does its free month
    CHANGED = "changed"  # its cut free month is a full one again


# Two accounts can share a typed number; the answer says the most that was done.
MOST_TELLING: Final = (AccountOutcome.CHANGED, AccountOutcome.PAID, AccountOutcome.UNCHANGED)


@dataclass(frozen=True)
class FreeMonthGiven:
    removed: int  # fingerprints taken off the list
    account: AccountOutcome


async def count_listed(connection: AsyncConnection) -> int:
    return await connection.scalar(select(func.count()).select_from(free_month_fingerprints)) or 0


async def give_free_month_again(
    connection: AsyncConnection, master_key: bytes, typed: str
) -> FreeMonthGiven:
    """In the caller's transaction, so the list and the account change together or not at all."""
    identifiers = candidates(typed)
    outcomes: set[AccountOutcome] = set()
    for user_id in await _accounts_with(connection, identifiers):
        outcomes.add(await _restore_free_month(connection, user_id))
        identifiers += await identifiers_of(connection, user_id)
    key = free_month_list_key(master_key)
    prints = {fingerprint(key, identifier) for identifier in identifiers}
    removed = await connection.execute(
        delete(free_month_fingerprints).where(free_month_fingerprints.c.fingerprint.in_(prints))
    )
    outcome = next((each for each in MOST_TELLING if each in outcomes), AccountOutcome.NONE)
    return FreeMonthGiven(removed.rowcount, outcome)


async def _accounts_with(
    connection: AsyncConnection, identifiers: Collection[Identifier]
) -> list[uuid.UUID]:
    """The accounts any of these belongs to: one, unless a typed number happens to be one
    person's Telegram id and another's phone."""

    def values(kind: IdentifierKind) -> list[str]:
        return [normalised(each) for each in identifiers if each.kind == kind]

    # As text: a number typed too long for a Telegram id then matches nobody, not an error.
    telegram_id = cast(users.c.telegram_user_id, String)
    has_account = union(
        select(users.c.user_id).where(telegram_id.in_(values(IdentifierKind.TELEGRAM))),
        select(whatsapp_accounts.c.user_id).where(
            func.lower(whatsapp_accounts.c.whatsapp_id).in_(values(IdentifierKind.WHATSAPP))
            | whatsapp_accounts.c.phone.in_(values(IdentifierKind.PHONE))
        ),
        select(account_emails.c.user_id).where(
            account_emails.c.email_key.in_(values(IdentifierKind.EMAIL))
        ),
    )
    return list((await connection.scalars(has_account)).all())


async def _restore_free_month(connection: AsyncConnection, user_id: uuid.UUID) -> AccountOutcome:
    """Clears the day the free month was cut to; plan_on then counts the full month."""
    await take_turn(connection, user_id)  # a payment approved at this moment goes first or after
    has_paid_days = exists().where(paid_periods.c.user_id == user_id)
    if await connection.scalar(select(has_paid_days)):
        return AccountOutcome.PAID
    cleared = await connection.execute(
        update(users)
        .where(users.c.user_id == user_id, users.c.free_month_ends_on.is_not(None))
        .values(free_month_ends_on=None)
    )
    return AccountOutcome.CHANGED if cleared.rowcount else AccountOutcome.UNCHANGED
