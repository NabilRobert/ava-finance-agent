"""The deletion day for not paying (src/ava/plans/unpaid.py: deletion_day, D160): 30 days after
the first frozen day, or a week after a proof turned down, an approval undone or a request
cancelled after its proof if that is later. plan_on gives it, so the admin's list shows the
same day; the list shows none while a proof waits, and none for a test user."""

import uuid
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta

from sqlalchemy import update

from ava.content.payment_tables import payment_requests
from ava.content.tables import users
from ava.payments.vocabulary import RequestState
from ava.plans.plan_on import plan_on
from ava.plans.unpaid import UnpaidDates, deletion_day

from ...conftest import Databases
from ...support.ava_client import admin_headers, ava_client
from ...support.plans import ask_for_a_renewal, person_who_joined
from ...support.scripted_model import failing_model, services_with

DAYS = UnpaidDates(frozen_on=date(2027, 3, 4), deleted_on=date(2027, 4, 3))
STARTS_ON = date(2027, 2, 1)
JOINED_BEFORE = datetime(2027, 1, 10, tzinfo=UTC)  # free to 28 February, frozen from 4 March
FROZEN = datetime(2027, 4, 1, 5, tzinfo=UTC)  # 12:00 in Jakarta, two days before the deletion


def test_with_no_decision_it_is_30_days_after_the_first_frozen_day() -> None:
    assert deletion_day(DAYS, None) == date(2027, 4, 3)


def test_a_proof_turned_down_late_leaves_a_week() -> None:
    assert deletion_day(DAYS, date(2027, 3, 31)) == date(2027, 4, 7)


def test_an_old_decision_does_not_move_it() -> None:
    assert deletion_day(DAYS, date(2027, 3, 1)) == date(2027, 4, 3)


async def _decided(databases: Databases, user_id: uuid.UUID, state: RequestState) -> None:
    decided_at = datetime(2027, 3, 31, 5, tzinfo=UTC)
    await ask_for_a_renewal(databases, user_id, state, decided_at)
    async with databases.owner.begin() as connection:
        await connection.execute(
            update(payment_requests)
            .where(payment_requests.c.user_id == user_id)
            .values(decided_at=decided_at)
        )


async def _deleted_on(databases: Databases, user_id: uuid.UUID) -> date | None:
    async with databases.app.connect() as connection:
        today = await plan_on(connection, user_id, FROZEN, STARTS_ON)
    assert today is not None and today.reason == "unpaid"
    return None if today.unpaid is None else today.unpaid.deleted_on


async def test_a_rejected_proof_moves_the_deletion_a_week_on(databases: Databases) -> None:
    user_id = await person_who_joined(databases, JOINED_BEFORE)
    await _decided(databases, user_id, RequestState.REJECTED)
    assert await _deleted_on(databases, user_id) == date(2027, 4, 7)


async def test_an_undone_approval_moves_it_too(databases: Databases) -> None:
    user_id = await person_who_joined(databases, JOINED_BEFORE)
    await _decided(databases, user_id, RequestState.UNDONE)
    assert await _deleted_on(databases, user_id) == date(2027, 4, 7)


async def test_a_request_cancelled_before_any_proof_does_not(databases: Databases) -> None:
    user_id = await person_who_joined(databases, JOINED_BEFORE)
    await _decided(databases, user_id, RequestState.CANCELLED)
    assert await _deleted_on(databases, user_id) == date(2027, 4, 3)


async def test_cancelling_after_a_proof_keeps_the_week_a_turn_down_gave(
    databases: Databases,
) -> None:
    """Bug 278: cancelling writes over the turned-down time, and is one itself."""
    user_id = await person_who_joined(databases, JOINED_BEFORE)
    await _decided(databases, user_id, RequestState.CANCELLED)
    async with databases.owner.begin() as connection:
        await connection.execute(
            update(payment_requests)
            .where(payment_requests.c.user_id == user_id)
            .values(proof_sent_at=datetime(2027, 3, 30, tzinfo=UTC))
        )
    assert await _deleted_on(databases, user_id) == date(2027, 4, 7)


async def _listed_days(databases: Databases) -> dict[str, tuple[str | None, str | None]]:
    now = datetime.now(UTC)
    services = replace(services_with(failing_model()), plans_start_on=now.date() - timedelta(60))
    async with ava_client(databases.app, services) as client:
        response = await client.get("/v1/admin/people", headers=admin_headers())
    return {
        person["user_id"]: (person["unpaid_frozen_on"], person["unpaid_deleted_on"])
        for person in response.json()["people"]
    }


async def _unpaid_person(databases: Databases, is_test_user: bool = False) -> uuid.UUID:
    """Joined before plans started 60 days ago: unpaid since the free month ended."""
    user_id = await person_who_joined(databases, datetime.now(UTC) - timedelta(days=70))
    async with databases.owner.begin() as connection:
        await connection.execute(
            update(users).where(users.c.user_id == user_id).values(is_test_user=is_test_user)
        )
    return user_id


async def test_the_admins_list_shows_the_freeze_and_deletion_days(databases: Databases) -> None:
    user_id = await _unpaid_person(databases)
    frozen_on, deleted_on = (await _listed_days(databases))[str(user_id)]
    assert frozen_on is not None and deleted_on is not None
    gap = date.fromisoformat(deleted_on) - date.fromisoformat(frozen_on)
    assert gap == timedelta(days=30)


async def test_the_admins_list_shows_no_days_for_a_test_user(databases: Databases) -> None:
    user_id = await _unpaid_person(databases, is_test_user=True)
    assert (await _listed_days(databases))[str(user_id)] == (None, None)


async def test_the_admins_list_shows_no_days_while_a_proof_waits(databases: Databases) -> None:
    user_id = await _unpaid_person(databases)
    await ask_for_a_renewal(databases, user_id, RequestState.PROOF_SENT, datetime.now(UTC))
    assert (await _listed_days(databases))[str(user_id)] == (None, None)
