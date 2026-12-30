"""D160's first fields: the days an account freezes and is deleted for not paying
(src/ava/plans/unpaid.py), the test user mark, and where the API carries them: the plan, a
refusal, a reminder and the admin's list. The freeze itself comes with D160's core."""

import json
import uuid
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta

import pytest
from sqlalchemy import update

from ava.api.plan_reminders import PlanReminderJson
from ava.api.shared import refused_read
from ava.content.tables import users
from ava.metadata.vocabulary import RefusalReason
from ava.plans.named_days import NamedDays
from ava.plans.plan_on import plan_on
from ava.plans.reminder_kinds import ReminderKind
from ava.plans.reminder_reads import DueReminder
from ava.plans.reminders import BELL_KINDS
from ava.plans.unpaid import UnpaidDates, unpaid_dates
from ava.request.gates import RefusedError, UnpaidAccount

from ...conftest import Databases
from ...support.ava_client import admin_headers, ava_client, headers
from ...support.plans import person_who_joined
from ...support.scripted_model import failing_model, services_with

STARTS_ON = date(2027, 2, 1)
JOINED_BEFORE = datetime(2027, 1, 10, tzinfo=UTC)
IN_THE_FREE_MONTH = datetime(2027, 2, 10, 5, tzinfo=UTC)
# The free month from 1 February ends on 28 February: extra days 1 to 3 March.
FREE_MONTH_DAYS = UnpaidDates(frozen_on=date(2027, 3, 4), deleted_on=date(2027, 4, 3))


async def _mark_test_user(databases: Databases, user_id: uuid.UUID) -> None:
    async with databases.owner.begin() as connection:
        await connection.execute(
            update(users).where(users.c.user_id == user_id).values(is_test_user=True)
        )


def test_the_briefs_example_freezes_on_8_march_and_deletes_on_7_april() -> None:
    # Joins 5 February: free until 4 March, extra days 5 to 7 March.
    assert unpaid_dates(date(2027, 3, 4)) == UnpaidDates(date(2027, 3, 8), date(2027, 4, 7))


async def test_the_plan_names_the_freeze_and_deletion_days_after_its_end(
    databases: Databases,
) -> None:
    user_id = await person_who_joined(databases, JOINED_BEFORE)
    async with databases.app.connect() as connection:
        found = await plan_on(connection, user_id, IN_THE_FREE_MONTH, STARTS_ON)
    assert found is not None
    assert (found.unpaid, found.is_test_user) == (FREE_MONTH_DAYS, False)


async def test_a_test_user_has_no_freeze_or_deletion_days(databases: Databases) -> None:
    user_id = await person_who_joined(databases, JOINED_BEFORE)
    await _mark_test_user(databases, user_id)
    async with databases.app.connect() as connection:
        found = await plan_on(connection, user_id, IN_THE_FREE_MONTH, STARTS_ON)
    assert found is not None
    assert (found.unpaid, found.is_test_user) == (None, True)


async def test_get_plan_carries_the_days_and_the_test_user_mark(databases: Databases) -> None:
    now = datetime.now(UTC)
    user_id = await person_who_joined(databases, now - timedelta(days=40))
    starts_on = now.date() - timedelta(days=2)  # joined before: in the free month
    services = replace(services_with(failing_model()), plans_start_on=starts_on)
    async with ava_client(databases.app, services) as client:
        response = await client.get("/v1/plan", params={"user_id": str(user_id)}, headers=headers())
    answer = response.json()
    days = unpaid_dates(date.fromisoformat(answer["ends_on"]))
    assert (answer["frozen_on"], answer["deleted_on"]) == (
        days.frozen_on.isoformat(),
        days.deleted_on.isoformat(),
    )
    assert (answer["is_test_user"], answer["is_proof_waiting"]) == (False, False)
    assert answer["free_month_ends_on"] == answer["ends_on"]  # D160: nothing paid follows it


async def test_get_plan_marks_a_test_user_with_no_days(databases: Databases) -> None:
    now = datetime.now(UTC)
    user_id = await person_who_joined(databases, now - timedelta(days=40))
    await _mark_test_user(databases, user_id)
    services = replace(
        services_with(failing_model()), plans_start_on=now.date() - timedelta(days=2)
    )
    async with ava_client(databases.app, services) as client:
        response = await client.get("/v1/plan", params={"user_id": str(user_id)}, headers=headers())
    answer = response.json()
    assert (answer["is_test_user"], answer["frozen_on"], answer["deleted_on"]) == (True, None, None)


def test_an_unpaid_refusal_carries_its_freeze_and_deletion_days() -> None:
    user_id = uuid.uuid4()
    unpaid = UnpaidAccount(user_id, NamedDays(date(2027, 3, 4), date(2027, 4, 3)))
    response = refused_read(RefusedError(RefusalReason.UNPAID, unpaid=unpaid))
    assert (response.status_code, json.loads(bytes(response.body))) == (
        403,
        {
            "status": "refused",
            "reason": "unpaid",
            "user_id": str(user_id),
            "frozen_on": "2027-03-04",
            "deleted_on": "2027-04-03",
            "turned_down_at": None,
        },
    )


def test_a_requested_freeze_carries_no_unpaid_days() -> None:
    response = refused_read(RefusedError(RefusalReason.FROZEN))
    assert response.body == b'{"status":"refused","reason":"frozen"}'


def test_every_reminder_names_the_freeze_and_deletion_days() -> None:
    reminder = DueReminder(uuid.uuid4(), ReminderKind.ENDS_SOON, date(2027, 2, 28))
    shown = PlanReminderJson.of(reminder, NamedDays(date(2027, 3, 4), date(2027, 4, 3)))
    assert shown is not None
    assert (shown.frozen_on, shown.deleted_on) == (date(2027, 3, 4), date(2027, 4, 3))


@pytest.mark.parametrize("days", [None, NamedDays(date(2027, 3, 4), None)])
def test_a_reminder_waits_while_there_is_no_deletion_day_to_name(days: NamedDays | None) -> None:
    ends_on = date(2027, 2, 28)
    shown = {
        kind
        for kind in ReminderKind
        if PlanReminderJson.of(DueReminder(uuid.uuid4(), kind, ends_on), days)
    }
    assert shown == {ReminderKind.PLAN_STARTED, ReminderKind.ACTIVE_AGAIN}


def test_every_reminder_kind_has_its_copy_in_the_bell() -> None:
    assert set(BELL_KINDS) == set(ReminderKind)


async def test_the_admins_list_marks_test_users(databases: Databases) -> None:
    tester = await person_who_joined(databases, JOINED_BEFORE)
    newcomer = await person_who_joined(databases, JOINED_BEFORE)
    await _mark_test_user(databases, tester)
    async with ava_client(databases.app) as client:
        response = await client.get("/v1/admin/people", headers=admin_headers())
    marks = {person["user_id"]: person["is_test_user"] for person in response.json()["people"]}
    assert (marks[str(tester)], marks[str(newcomer)]) == (True, False)
