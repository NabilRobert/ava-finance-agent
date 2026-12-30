"""The mark that keeps a free month the admin gave (users.is_free_month_given, D161, bug 290):
a chat connecting at the same moment can't cut the month, whichever of the two is first, and
someone with paid days is marked as well. The doors a person comes in by, one after the other,
are in test_free_month_doors.py."""

import asyncio
import base64
import uuid
from datetime import UTC, date, datetime

from sqlalchemy import delete, insert, select

from ava.content.blocked_tables import free_month_fingerprints
from ava.content.plan_tables import paid_periods
from ava.content.tables import users
from ava.deletion.blocked_list import Identifier, IdentifierKind, fingerprint
from ava.payments.requests import take_turn
from ava.plans.free_month_again import AccountOutcome, FreeMonthGiven, give_free_month_again
from ava.plans.free_month_list import free_month_list_key, note_if_free_month_used

from ...conftest import Databases
from ...support.ava_client import MASTER_KEY
from ...support.payments import STARTS_ON
from ...support.plans import add_paid_period
from ...support.waiting import wait_until_blocked
from ...support.whatsapp_people import ready_person

MASTER = base64.b64decode(MASTER_KEY)
NOW = datetime(2027, 3, 10, 5, tzinfo=UTC)
TELEGRAM_ID = 555_290


async def _listed_person(databases: Databases) -> uuid.UUID:
    """Someone whose Telegram is on the list, and whose month isn't cut yet."""
    user_id = await ready_person(databases.app, telegram_user_id=TELEGRAM_ID)
    await _list_their_telegram(databases)
    return user_id


async def _list_their_telegram(databases: Databases) -> None:
    telegram = Identifier(IdentifierKind.TELEGRAM, str(TELEGRAM_ID))
    async with databases.owner.begin() as connection:
        await connection.execute(
            insert(free_month_fingerprints).values(
                fingerprint=fingerprint(free_month_list_key(MASTER), telegram),
                identifier_kind=telegram.kind.value,
                listed_on=NOW.date(),
            )
        )


async def _connect(databases: Databases, user_id: uuid.UUID) -> bool:
    """What every connect does last; True: the month was cut."""
    async with databases.app.begin() as connection:
        return await note_if_free_month_used(connection, MASTER, user_id, NOW)


async def _give(databases: Databases) -> FreeMonthGiven:
    async with databases.app.begin() as connection:
        return await give_free_month_again(connection, MASTER, str(TELEGRAM_ID), NOW, STARTS_ON)


async def _cut_on(databases: Databases, user_id: uuid.UUID) -> date | None:
    async with databases.owner.connect() as connection:
        return await connection.scalar(
            select(users.c.free_month_ends_on).where(users.c.user_id == user_id)
        )


async def test_a_connect_that_read_the_list_before_the_gift_does_not_cut_the_month(
    databases: Databases,
) -> None:
    user_id = await _listed_person(databases)
    async with databases.app.begin() as admin:
        await give_free_month_again(admin, MASTER, str(TELEGRAM_ID), NOW, STARTS_ON)
        connecting = asyncio.create_task(_connect(databases, user_id))
        await wait_until_blocked(databases.owner, "the connect to wait for the gift")
    assert await connecting is False
    assert await _cut_on(databases, user_id) is None


async def test_a_gift_that_waited_for_a_connect_gives_back_what_it_cut(
    databases: Databases,
) -> None:
    user_id = await _listed_person(databases)
    async with databases.app.begin() as connecting:
        assert await note_if_free_month_used(connecting, MASTER, user_id, NOW)
        giving = asyncio.create_task(_give(databases))
        await wait_until_blocked(databases.owner, "the gift to wait for the connect")
    assert (await giving).account.outcome == AccountOutcome.CHANGED
    assert await _cut_on(databases, user_id) is None


async def test_a_payment_approved_at_the_same_moment_is_seen_by_the_gift(
    databases: Databases,
) -> None:
    user_id = await _listed_person(databases)
    async with databases.owner.begin() as approving:
        await take_turn(approving, user_id)
        giving = asyncio.create_task(_give(databases))
        await wait_until_blocked(databases.owner, "the gift to wait for the approval")
        await add_paid_period(databases, user_id, date(2027, 3, 1), date(2027, 3, 31))
    assert (await giving).account.outcome == AccountOutcome.PAID


async def test_a_second_connect_says_the_month_was_cut_already(databases: Databases) -> None:
    user_id = await _listed_person(databases)
    assert [await _connect(databases, user_id) for _ in range(2)] == [True, True]


async def test_someone_with_paid_days_keeps_the_gift_when_the_payment_is_undone(
    databases: Databases,
) -> None:
    user_id = await _listed_person(databases)
    await add_paid_period(databases, user_id, date(2027, 3, 1), date(2027, 3, 31))
    assert (await _give(databases)).account.outcome == AccountOutcome.PAID
    await _list_their_telegram(databases)  # as if another old account had it too
    async with databases.owner.begin() as connection:
        await connection.execute(delete(paid_periods).where(paid_periods.c.user_id == user_id))
    assert await _connect(databases, user_id) is False
    assert await _cut_on(databases, user_id) is None
