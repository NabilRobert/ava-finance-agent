"""The deletion day a text may name (src/ava/plans/named_days.py, bug 269): the day the deletion
job will keep to, or none. The admin's list, GET /v1/plan and the refusal all read it here."""

import uuid
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta

import pytest
from sqlalchemy import update

from ava.api.shared import refused_read
from ava.content.tables import users
from ava.payments.vocabulary import RequestState
from ava.plans.named_days import NamedDays, named_days_of
from ava.request.gates import Admission, RefusedError, check_people

from ...conftest import Databases
from ...support.ava_client import admin_headers, ava_client, headers
from ...support.plans import ask_for_a_renewal, person_who_joined
from ...support.scripted_model import failing_model, services_with
from ...support.unpaid import (
    DELETED_ON,
    STARTS_ON,
    WARNED_ON,
    add_request,
    noon,
    set_person,
    tell_day,
    unpaid_person,
)

A_DAY = timedelta(days=1)
FROZEN_FROM = date(2027, 3, 8)
TURNED_DOWN_ON = DELETED_ON - A_DAY


async def _named(databases: Databases, user_id: uuid.UUID, on: date) -> NamedDays | None:
    async with databases.app.connect() as connection:
        return await named_days_of(connection, user_id, noon(on), STARTS_ON)


async def _day_named(databases: Databases, user_id: uuid.UUID, on: date) -> date | None:
    days = await _named(databases, user_id, on)
    assert days is not None and days.frozen_on == FROZEN_FROM
    return days.deleted_on


async def test_from_the_free_month_to_the_deletion_the_same_day_is_named(
    databases: Databases,
) -> None:
    user_id = await unpaid_person(databases)
    for today in (FROZEN_FROM - 10 * A_DAY, FROZEN_FROM - A_DAY, FROZEN_FROM, DELETED_ON):
        assert await _day_named(databases, user_id, today) == DELETED_ON


async def test_a_payment_turned_down_names_a_day_a_week_later(databases: Databases) -> None:
    user_id = await unpaid_person(databases)
    await add_request(databases, user_id, RequestState.REJECTED, TURNED_DOWN_ON)
    named = await _named(databases, user_id, TURNED_DOWN_ON)
    assert named == NamedDays(FROZEN_FROM, TURNED_DOWN_ON + 7 * A_DAY, noon(TURNED_DOWN_ON))


@pytest.mark.parametrize("state", [RequestState.PROOF_SENT, RequestState.APPROVED])
async def test_no_day_is_named_while_a_payment_waits(
    databases: Databases, state: RequestState
) -> None:
    user_id = await unpaid_person(databases)
    await add_request(databases, user_id, state, WARNED_ON)
    assert await _day_named(databases, user_id, WARNED_ON) is None


async def test_no_day_is_named_while_paused_at_their_request(databases: Databases) -> None:
    user_id = await unpaid_person(databases)
    await set_person(databases, user_id, frozen_at=noon(WARNED_ON))
    assert await _day_named(databases, user_id, WARNED_ON) is None


async def test_a_day_that_has_passed_is_never_named(databases: Databases) -> None:
    user_id = await unpaid_person(databases)
    for days_late in range(1, 40):
        today = DELETED_ON + days_late * A_DAY
        named = await _day_named(databases, user_id, today)
        assert named is None or named > today


async def test_a_day_told_for_later_is_the_one_named(databases: Databases) -> None:
    user_id = await unpaid_person(databases)
    later = DELETED_ON + 3 * A_DAY
    await tell_day(databases, user_id, WARNED_ON + 3 * A_DAY, later)
    assert await _day_named(databases, user_id, DELETED_ON) == later


async def test_a_test_user_has_no_days_and_neither_has_anyone_while_plans_are_off(
    databases: Databases,
) -> None:
    user_id = await unpaid_person(databases)
    async with databases.app.connect() as connection:
        assert await named_days_of(connection, user_id, noon(WARNED_ON), None) is None
    await set_person(databases, user_id, is_test_user=True)
    assert await _named(databases, user_id, WARNED_ON) is None


# The real clock: joined before plans started, unpaid since the free month ended.


async def _long_unpaid(databases: Databases, starts_on: date) -> uuid.UUID:
    joined = datetime.combine(starts_on, datetime.min.time(), UTC) - timedelta(days=10)
    return await person_who_joined(databases, joined)


async def _refusal(databases: Databases, user_id: uuid.UUID, starts_on: date) -> RefusedError:
    admission = Admission("caller", None, user_id, None)
    async with databases.app.connect() as connection:
        with pytest.raises(RefusedError) as refused:
            await check_people(connection, admission, "record", starts_on=starts_on)
    return refused.value


async def test_long_after_the_30_days_nothing_names_a_day_in_the_past(
    databases: Databases,
) -> None:
    today = datetime.now(UTC).date()
    starts_on = today - timedelta(days=200)
    user_id = await _long_unpaid(databases, starts_on)
    services = replace(services_with(failing_model()), plans_start_on=starts_on)
    async with ava_client(databases.app, services) as client:
        params = {"user_id": str(user_id)}
        plan = (await client.get("/v1/plan", params=params, headers=headers())).json()
        people = (await client.get("/v1/admin/people", headers=admin_headers())).json()["people"]
    refusal = (await _refusal(databases, user_id, starts_on)).unpaid_fields()
    named = [plan["deleted_on"], people[0]["unpaid_deleted_on"], refusal["deleted_on"]]
    assert len(set(named)) == 1 and date.fromisoformat(str(named[0])) > today


async def test_a_refusal_carries_the_payment_decision_its_day_comes_from(
    databases: Databases,
) -> None:
    now = datetime.now(UTC)
    starts_on = now.date() - timedelta(days=60)
    user_id = await _long_unpaid(databases, starts_on)
    await add_request(databases, user_id, RequestState.REJECTED, now.date() - A_DAY)
    refusal = await _refusal(databases, user_id, starts_on)
    body = refused_read(refusal).body
    turned_down_at = refusal.unpaid_fields()["turned_down_at"]
    assert turned_down_at == noon(now.date() - A_DAY).isoformat()
    assert str(user_id).encode() in bytes(body)


async def _listed_days(databases: Databases) -> dict[str, tuple[str | None, str | None]]:
    starts_on = datetime.now(UTC).date() - timedelta(days=60)
    services = replace(services_with(failing_model()), plans_start_on=starts_on)
    async with ava_client(databases.app, services) as client:
        response = await client.get("/v1/admin/people", headers=admin_headers())
    return {
        person["user_id"]: (person["unpaid_frozen_on"], person["unpaid_deleted_on"])
        for person in response.json()["people"]
    }


async def test_the_admins_list_shows_no_days_for_a_test_user_or_while_a_proof_waits(
    databases: Databases,
) -> None:
    starts_on = datetime.now(UTC).date() - timedelta(days=60)
    tester, waiting, unpaid = [await _long_unpaid(databases, starts_on) for _ in range(3)]
    async with databases.owner.begin() as connection:
        await connection.execute(
            update(users).where(users.c.user_id == tester).values(is_test_user=True)
        )
    await ask_for_a_renewal(databases, waiting, RequestState.PROOF_SENT, datetime.now(UTC))
    listed = await _listed_days(databases)
    assert listed[str(tester)] == listed[str(waiting)] == (None, None)
    assert None not in listed[str(unpaid)]
