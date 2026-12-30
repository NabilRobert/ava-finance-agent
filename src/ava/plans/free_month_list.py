"""The free month once per person (D160): who deleted an account after its free month began
doesn't get a second one by signing up again.

When the purge deletes someone whose free month had begun (plans on, not a test user), it
first keeps a keyed fingerprint of each identifier they had, as the blocked list does
(deletion/blocked_list.py: identifiers_of, fingerprint), but with the list's own key. When an
identifier is added (Telegram's registration, Connect Telegram, WhatsApp's sign-up and
connect, a web sign-up or a new email), `note_if_free_month_used` checks all the person's
identifiers. On a match their free month ends the day before (`users.free_month_ends_on`), so
their 3 extra days start that day. Set once, never moved, never for a test user, nor for
someone the admin gave the month to (`users.is_free_month_given`, plans/free_month_again.py,
which also clears it); paid days are untouched (plans/plan_on.py).
"""

import uuid
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Final
from zoneinfo import ZoneInfo

from sqlalchemy import exists, func, literal, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncConnection

from ava.content.blocked_tables import free_month_fingerprints
from ava.content.plan_tables import paid_periods
from ava.content.tables import users
from ava.crypto import derived_key
from ava.deletion.blocked_list import fingerprint, identifiers_of
from ava.people.default_zone import DEFAULT_TIME_ZONE
from ava.plans.plan_on import plan_on, proof_waits

FREE_MONTH_KEY_CONTEXT: Final = b"yosan free month list v1"


def free_month_list_key(master_key: bytes) -> bytes:
    """The list's own key, apart from the blocked list's."""
    return derived_key(master_key, FREE_MONTH_KEY_CONTEXT)


@dataclass(frozen=True)
class FreeMonthList:
    """What the purge needs to keep the list: its key and when plans start."""

    key: bytes
    starts_on: date | None  # None: plans never set, so nobody has had a free month


async def keep_free_month_used(
    connection: AsyncConnection, free_month: FreeMonthList | None, user_id: uuid.UUID, now: datetime
) -> bool:
    """Called by the purge just before it deletes a person: their identifiers are listed when
    their free month had begun. False, and nothing kept, otherwise or without the list."""
    if free_month is None:
        return False
    today = await plan_on(connection, user_id, now, free_month.starts_on)
    if today is None or today.is_test_user:
        return False
    for identifier in await identifiers_of(connection, user_id):
        await connection.execute(
            insert(free_month_fingerprints)
            .values(
                fingerprint=fingerprint(free_month.key, identifier),
                identifier_kind=identifier.kind.value,
                listed_on=now.date(),
            )
            .on_conflict_do_nothing()
        )
    return True


async def note_if_free_month_used(
    connection: AsyncConnection, master_key: bytes, user_id: uuid.UUID | None, now: datetime
) -> bool:
    """After an identifier is added: on a match, the person's free month ends the day before
    today, in their own zone. True on a match, whether the day was set now or before. Left
    alone for someone the admin gave the month to (bug 290), for a test user, and for someone
    with paid days, or a proof waiting or approved (bug 273): cutting the
    free month would leave unpaid days before what they paid for. `user_id` None: no account
    was made or linked, so nothing to do."""
    if user_id is None:
        return False
    person = (
        await connection.execute(
            select(
                users.c.time_zone,
                users.c.is_test_user,
                users.c.free_month_ends_on,
                users.c.is_free_month_given,
            ).where(users.c.user_id == user_id)
        )
    ).one()
    today = now.astimezone(ZoneInfo(person.time_zone or DEFAULT_TIME_ZONE)).date()
    is_left_alone = person.is_test_user or person.is_free_month_given
    if is_left_alone or await _has_paid(connection, user_id, today):
        return False
    if not await _is_listed(connection, free_month_list_key(master_key), user_id):
        return False
    # Asked again here: the admin may have given the month since the list was read.
    cut = await connection.execute(
        update(users)
        .where(
            users.c.user_id == user_id,
            users.c.free_month_ends_on.is_(None),
            users.c.is_free_month_given.is_(False),
        )
        .values(free_month_ends_on=today - timedelta(days=1))
    )
    return bool(cut.rowcount) or person.free_month_ends_on is not None


async def _has_paid(connection: AsyncConnection, user_id: uuid.UUID, today: date) -> bool:
    paid = exists().where(paid_periods.c.user_id == user_id)
    waiting = proof_waits(literal(user_id), literal(today))
    return bool(await connection.scalar(select(paid | waiting)))


async def _is_listed(connection: AsyncConnection, key: bytes, user_id: uuid.UUID) -> bool:
    prints = [fingerprint(key, each) for each in await identifiers_of(connection, user_id)]
    if not prints:
        return False
    found = await connection.scalar(
        select(func.count())
        .select_from(free_month_fingerprints)
        .where(free_month_fingerprints.c.fingerprint.in_(prints))
    )
    return bool(found)
