"""The admin lets someone the free-month list caught wrongly have their free month (D161).

The admin types one identifier, read as the blocked list reads it
(deletion/blocked_list.py: candidates). Its fingerprint goes, which helps the next sign-up.
Someone who already has an account had their month cut when they signed up
(plans/free_month_list.py), so that is undone too: the month ends a full month from its first
day again. The account is marked too (`users.is_free_month_given`): a deleted account may have
left identifiers this one doesn't have yet, and connecting one later would cut the month once
more. They can't be found now, as a fingerprint doesn't say whose it is.

All the identifiers the account has leave the list with the typed one. Without an account
there is nobody to mark, so only what was typed is let through.

The month given back is the one from their first day, not a new one from today, so it may be
over already. The answer therefore names its last day, as plan_on works it out.
"""

import uuid
from collections.abc import Collection
from dataclasses import dataclass
from datetime import date, datetime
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
from ava.plans.free_month_list import free_month_list_key
from ava.plans.plan_on import plan_on


class AccountOutcome(StrEnum):
    """What happened to the account the typed identifier belongs to."""

    NONE = "none"  # no account has it: only the list changed
    UNCHANGED = "unchanged"  # its free month was never cut
    PAID = "paid"  # it has paid days, which stay as they are, and so does its free month
    CHANGED = "changed"  # its cut free month is a full one again


# Two accounts can share a typed number; the answer says the most that was done.
MOST_TELLING: Final = (AccountOutcome.CHANGED, AccountOutcome.PAID, AccountOutcome.UNCHANGED)


@dataclass(frozen=True)
class AccountAfter:
    """The account once its free month was given back, or left as it was."""

    outcome: AccountOutcome
    # The free month's last day. None: no account, plans have not started, or a test user, who
    # needs none.
    free_month_ends_on: date | None = None
    is_free_month_over: bool = False  # that day has passed, on the person's own clock


@dataclass(frozen=True)
class FreeMonthGiven:
    removed: int  # fingerprints taken off the list
    account: AccountAfter


async def count_listed(connection: AsyncConnection) -> int:
    return await connection.scalar(select(func.count()).select_from(free_month_fingerprints)) or 0


async def give_free_month_again(
    connection: AsyncConnection,
    master_key: bytes,
    typed: str,
    now: datetime,
    starts_on: date | None,
) -> FreeMonthGiven:
    """In the caller's transaction, so the list and the account change together or not at all."""
    identifiers = candidates(typed)
    accounts: list[AccountAfter] = []
    for user_id in await _accounts_with(connection, identifiers):
        outcome = await _restore_free_month(connection, user_id)
        accounts.append(await _account_after(connection, user_id, outcome, now, starts_on))
        identifiers += await identifiers_of(connection, user_id)
    key = free_month_list_key(master_key)
    prints = {fingerprint(key, identifier) for identifier in identifiers}
    removed = await connection.execute(
        delete(free_month_fingerprints).where(free_month_fingerprints.c.fingerprint.in_(prints))
    )
    accounts.sort(key=lambda account: MOST_TELLING.index(account.outcome))
    return FreeMonthGiven(
        removed.rowcount, accounts[0] if accounts else AccountAfter(AccountOutcome.NONE)
    )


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
    """Marks the person, so nothing cuts their free month from now on, and clears the day it was
    cut to; plan_on then counts the full month. With paid days that day stays as it is."""
    person = users.c.user_id == user_id
    # First, as it holds their row: a payment being approved or a chat connecting at this moment
    # is over before the paid days are read, or waits until the gift is kept.
    await connection.execute(update(users).where(person).values(is_free_month_given=True))
    has_paid_days = exists().where(paid_periods.c.user_id == user_id)
    if await connection.scalar(select(has_paid_days)):
        return AccountOutcome.PAID
    cleared = await connection.execute(
        update(users)
        .where(person, users.c.free_month_ends_on.is_not(None))
        .values(free_month_ends_on=None)
    )
    return AccountOutcome.CHANGED if cleared.rowcount else AccountOutcome.UNCHANGED


async def _account_after(
    connection: AsyncConnection,
    user_id: uuid.UUID,
    outcome: AccountOutcome,
    now: datetime,
    starts_on: date | None,
) -> AccountAfter:
    plan = await plan_on(connection, user_id, now, starts_on)
    if plan is None or plan.free_month_ends_on is None:
        return AccountAfter(outcome)
    return AccountAfter(outcome, plan.free_month_ends_on, plan.today > plan.free_month_ends_on)
