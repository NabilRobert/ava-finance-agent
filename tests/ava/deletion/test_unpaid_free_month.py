"""Someone deleted for not paying doesn't come back to a second free month (D160): the unpaid
job leaves the fingerprints that sign-up looks for (src/ava/plans/free_month_list.py), and
deletes nobody while it can't. Made-up people in a throwaway database."""

import time
import uuid
from datetime import date, timedelta
from pathlib import Path

import httpx
import pytest
from sqlalchemy import select

from ava.agreement import CURRENT_VERSION
from ava.content.tables import users
from ava.deletion.owners import DeletionLists
from ava.deletion.unpaid_job import UnpaidRun
from ava.metadata.vocabulary import ApprovalStatus
from ava.signin.email_sender import FakeEmailSender

from ...conftest import Databases
from ...support.ava_client import headers
from ...support.unpaid import (
    DELETED_ON,
    JOINED,
    WARNED_ON,
    noon,
    set_person,
    tell_day,
    unpaid_person,
)
from ...support.unpaid_runs import Runs
from ...support.web_harness import ava_http

EMAIL = "dewi@example.com"
# Back on 10 May: the used free month ended the day before, so frozen from 13 May.
BACK_ON = date(2027, 5, 10)
BACK_WARNED_ON = date(2027, 6, 5)
BACK_DELETED_ON = date(2027, 6, 12)


@pytest.fixture
def runs(databases: Databases, tmp_path: Path) -> Runs:
    return Runs(databases, tmp_path)


async def _signed_up(client: httpx.AsyncClient) -> uuid.UUID:
    body = {"email": EMAIL, "agreement_version": CURRENT_VERSION, "proven_at": int(time.time())}
    answer = await client.post("/v1/email-signups", json=body, headers=headers())
    return uuid.UUID(answer.json()["user_id"])


async def _free_month_ended_on(databases: Databases, user_id: uuid.UUID) -> date | None:
    """None: they have a whole free month."""
    async with databases.owner.connect() as connection:
        return await connection.scalar(
            select(users.c.free_month_ends_on).where(users.c.user_id == user_id)
        )


async def test_someone_deleted_for_not_paying_has_no_free_month_on_coming_back(
    databases: Databases, runs: Runs, tmp_path: Path
) -> None:
    sender = FakeEmailSender()
    async with ava_http(databases, tmp_path, email_sender=sender, is_web_signup_on=True) as client:
        first = await _signed_up(client)
        assert await _free_month_ended_on(databases, first) is None
        # As once a chat is connected; an account without one goes after 7 days anyway.
        await set_person(
            databases, first, created_at=JOINED, approval_status=ApprovalStatus.APPROVED
        )
        await tell_day(databases, first, WARNED_ON, DELETED_ON)
        assert await runs.on(DELETED_ON) == UnpaidRun(deleted=1)
        again = await _signed_up(client)
    assert await _free_month_ended_on(databases, again) is not None


async def test_someone_back_with_a_used_free_month_is_deleted_like_anyone_else(
    databases: Databases, runs: Runs
) -> None:
    user_id = await unpaid_person(databases, is_warned=False)
    ended_on = BACK_ON - timedelta(days=1)
    await set_person(databases, user_id, created_at=noon(BACK_ON), free_month_ends_on=ended_on)
    await tell_day(databases, user_id, BACK_WARNED_ON, BACK_DELETED_ON)
    assert await runs.on(BACK_DELETED_ON - timedelta(days=1)) == UnpaidRun()
    assert await runs.on(BACK_DELETED_ON) == UnpaidRun(deleted=1)


async def test_without_the_lists_key_everyone_due_stays_until_it_is_there(
    databases: Databases, runs: Runs
) -> None:
    user_id = await unpaid_person(databases)
    without_the_key = await runs.on(DELETED_ON, lists=DeletionLists())
    assert without_the_key == UnpaidRun(waiting=1) and await runs.has(user_id)
    assert len(runs.heard) == 1 and "no AVA_MASTER_KEY for the free-month list" in runs.heard[0]
    assert await runs.on(DELETED_ON + timedelta(days=1)) == UnpaidRun(deleted=1)
