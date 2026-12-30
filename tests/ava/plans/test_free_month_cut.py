"""When a used free month is cut short, and what a waiting proof says (src/ava/plans/plan_on.py,
free_month_list.py, D160): a proof waits whatever the reason (bug 265), paid days or a proof
keep the free month whole (bug 273), and a match after the month ended cuts nothing."""

import base64
import uuid
from datetime import UTC, date, datetime, timedelta

import pytest
from sqlalchemy import select, update

from ava.content.tables import users
from ava.plans.free_month_list import (
    FreeMonthList,
    free_month_list_key,
    keep_free_month_used,
    note_if_free_month_used,
)
from ava.plans.plan_on import plan_on

from ...conftest import Databases
from ...support.ava_client import MASTER_KEY
from ...support.payments import STARTS_ON, Payer, add_payer, approved, with_a_proof
from ...support.plans import add_paid_period, person_who_joined

MASTER = base64.b64decode(MASTER_KEY)
LIST = FreeMonthList(free_month_list_key(MASTER), STARTS_ON)
TELEGRAM_ID = 555_002
NOW = datetime(2027, 3, 10, 5, tzinfo=UTC)  # 12:00 in Jakarta


async def _listed_newcomer(databases: Databases, joined: datetime) -> uuid.UUID:
    """A newcomer whose Telegram was on an account deleted after its free month began."""
    gone = await person_who_joined(databases, joined - timedelta(days=90))
    async with databases.owner.begin() as connection:
        await connection.execute(
            update(users).where(users.c.user_id == gone).values(telegram_user_id=TELEGRAM_ID)
        )
        await keep_free_month_used(connection, LIST, gone, NOW)
        await connection.execute(
            update(users).where(users.c.user_id == gone).values(telegram_user_id=None)
        )
    payer = await add_payer(databases, joined=joined)
    async with databases.owner.begin() as connection:
        await connection.execute(
            update(users)
            .where(users.c.user_id == payer.user_id)
            .values(telegram_user_id=TELEGRAM_ID)
        )
    return payer.user_id


async def _noted(databases: Databases, user_id: uuid.UUID, now: datetime) -> date | None:
    async with databases.app.begin() as connection:
        await note_if_free_month_used(connection, MASTER, user_id, now)
    async with databases.owner.connect() as connection:
        return await connection.scalar(
            select(users.c.free_month_ends_on).where(users.c.user_id == user_id)
        )


@pytest.mark.parametrize(
    ("joined_days_ago", "paid_until"),
    [
        (10, None),  # in the free month
        (60, date(2027, 3, 11)),  # a paid stretch's last days
        (29, None),  # the extra days: free until 8 March
    ],
)
async def test_a_proof_waits_whatever_the_reason(
    databases: Databases, joined_days_ago: int, paid_until: date | None
) -> None:
    payer = await add_payer(databases, joined=NOW - timedelta(days=joined_days_ago))
    if paid_until is not None:
        await add_paid_period(databases, payer.user_id, date(2027, 2, 12), paid_until)
    await with_a_proof(databases, payer, NOW)
    async with databases.app.connect() as connection:
        today = await plan_on(connection, payer.user_id, NOW, STARTS_ON)
    assert today is not None and today.reason != "unpaid" and today.payment_waiting == "check"


async def test_paid_days_keep_a_used_free_month_whole(databases: Databases) -> None:
    """Bug 273: paid on the 5th for the month after the free one, then the match on the 10th."""
    joined = NOW - timedelta(days=9)
    user_id = await _listed_newcomer(databases, joined)
    await add_paid_period(databases, user_id, date(2027, 4, 1), date(2027, 4, 30))
    assert await _noted(databases, user_id, NOW) is None
    async with databases.app.connect() as connection:
        later = await plan_on(connection, user_id, NOW + timedelta(days=5), STARTS_ON)
    assert later is not None and later.reason == "free_month"


@pytest.mark.parametrize("is_approved", [False, True])
async def test_a_proof_waiting_keeps_a_used_free_month_whole(
    databases: Databases, is_approved: bool
) -> None:
    user_id = await _listed_newcomer(databases, NOW - timedelta(days=9))
    payer = Payer(user_id)
    await (approved if is_approved else with_a_proof)(databases, payer, NOW)
    assert await _noted(databases, user_id, NOW) is None


async def test_a_match_after_the_free_month_ended_cuts_nothing(databases: Databases) -> None:
    """Free until 9 March by itself; the match on the 11th stores the 10th."""
    joined = datetime(2027, 2, 10, 5, tzinfo=UTC)
    user_id = await _listed_newcomer(databases, joined)
    assert await _noted(databases, user_id, NOW + timedelta(days=1)) == date(2027, 3, 10)
    async with databases.app.connect() as connection:
        today = await plan_on(connection, user_id, NOW, STARTS_ON)
    assert today is not None and (today.ends_on, today.is_free_month_used) == (
        date(2027, 3, 9),
        False,
    )
