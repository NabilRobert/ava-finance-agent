"""The number a payer gives the operator (D153): saving it, removing it, and what to offer.

Agreement v11 promises it: only people who sign up for a paid plan are asked, they can change
it at any time, and remove it while they aren't using or paying for a paid plan. It goes with
the account, by its foreign key. Never log a number.
"""

import uuid
from dataclasses import dataclass, field
from datetime import date, datetime

from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.content.contact_tables import contact_numbers
from ava.content.whatsapp_tables import whatsapp_accounts
from ava.payments.periods import standing_of
from ava.payments.requests import newest_request, settle_started, take_turn
from ava.payments.vocabulary import OPEN_STATES
from ava.people.phone_numbers import NumberProblem, read_number


@dataclass(frozen=True)
class ContactNumber:
    number: str | None = field(repr=False)  # E.164; None: none given
    # What to offer someone with none: the number WhatsApp gave Yosan. It is saved only when
    # they say so. None: WhatsApp gave none, or they have given a number.
    suggestion: str | None = field(repr=False)
    can_remove: bool


@dataclass(frozen=True)
class SavedNumber:
    number: str | None = field(repr=False)  # the one they have now; None: still none
    problem: NumberProblem | None  # None: it was saved


async def number_of(connection: AsyncConnection, user_id: uuid.UUID) -> str | None:
    """None: they gave none."""
    return await connection.scalar(
        select(contact_numbers.c.number).where(contact_numbers.c.user_id == user_id)
    )


async def has_number_held(connection: AsyncConnection, user_id: uuid.UUID) -> bool:
    """Whether they have given one, held until this transaction ends: a removal going on is
    waited for, and a later one waits. So a change can't bring back a number just removed."""
    held = select(contact_numbers.c.user_id).where(contact_numbers.c.user_id == user_id)
    return await connection.scalar(held.with_for_update()) is not None


async def contact_number_of(
    connection: AsyncConnection, user_id: uuid.UUID, now: datetime, starts_on: date | None
) -> ContactNumber:
    number = await number_of(connection, user_id)
    if number is None:
        return ContactNumber(None, await _whatsapp_number(connection, user_id), False)
    return ContactNumber(number, None, not await _is_paying(connection, user_id, now, starts_on))


async def _whatsapp_number(connection: AsyncConnection, user_id: uuid.UUID) -> str | None:
    """Kept by WhatsApp as digits with the country code; None when it gave none."""
    phone = await connection.scalar(
        select(whatsapp_accounts.c.phone).where(whatsapp_accounts.c.user_id == user_id)
    )
    return None if phone is None else read_number(f"+{phone.removeprefix('+')}")[0]


async def _is_paying(
    connection: AsyncConnection, user_id: uuid.UUID, now: datetime, starts_on: date | None
) -> bool:
    """A request open, paid days left, or the grace after them. The free month is no paid
    plan."""
    await settle_started(connection, now, user_id)
    if await newest_request(connection, user_id, OPEN_STATES) is not None:
        return True
    standing = await standing_of(connection, user_id, now, starts_on)
    if standing.paid_until is not None and standing.paid_until >= standing.today:
        return True
    return standing.plan is not None and standing.plan.reason in ("paid", "grace")


async def save_number(
    connection: AsyncConnection, user_id: uuid.UUID, typed: str, now: datetime
) -> SavedNumber:
    number, problem = read_number(typed)
    if number is None:
        return SavedNumber(await number_of(connection, user_id), problem)
    kept = {"number": number, "saved_at": now}
    await connection.execute(
        insert(contact_numbers)
        .values(user_id=user_id, **kept)
        .on_conflict_do_update(index_elements=[contact_numbers.c.user_id], set_=kept)
    )
    return SavedNumber(number, None)


async def remove_number(
    connection: AsyncConnection, user_id: uuid.UUID, now: datetime, starts_on: date | None
) -> bool:
    """False, and nothing changes, while they use or pay for a paid plan. Waits for a sign-up
    going on, so a request never ends up without a number."""
    await take_turn(connection, user_id)
    if await _is_paying(connection, user_id, now, starts_on):
        return False
    await connection.execute(delete(contact_numbers).where(contact_numbers.c.user_id == user_id))
    return True
