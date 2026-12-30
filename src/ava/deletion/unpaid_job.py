"""The daily job that deletes accounts frozen for not paying for 30 days (D160).

`ava purge-deletions` runs it last, with the owner's login, after the people who asked to
leave: those have a promised time, so unpaid accounts have a daily cap of their own and never
use up theirs (day_counts.py).

Who goes is decided by one pure function (plans/unpaid_decision.py). The job asks it for
everyone, then again for each person inside the transaction that deletes them, with their row
locked: approving a payment takes the same lock (payments/requests.py: take_turn), so either
the approval is seen here and nobody is deleted, or it comes after and finds nobody.

Nothing is deleted unless AVA_UNPAID_DELETION_ON is set, nor while the day plans started isn't
the one the job knows (start_day.py). The rows, files and records go as
/delete takes them (owners.py: delete_owner_in), with no further grace: the 30 days and the
warning were it. An account that fails with an error is left for the next day, and the others
go on. What the admin hears is in unpaid_alerts.py.

Each one deleted leaves a fingerprint that their free month was used, or they would come back
to a new one (plans/free_month_list.py). It needs the master key: without it everyone stays.
"""

import logging
import uuid
from dataclasses import dataclass
from datetime import date, datetime
from typing import Final

from sqlalchemy import Select, exists, select
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine

from ava.content.tables import memberships, users
from ava.content.unpaid_tables import UnpaidNote
from ava.deletion.day_counts import count_unpaid_deletion, unpaid_deleted_on
from ava.deletion.owners import DeletionLists, OwnerFiles, delete_owner_in, remove_files
from ava.deletion.start_day import is_start_day_right
from ava.deletion.unpaid_alerts import (
    CheckedAccount,
    NotedAccount,
    SendAlert,
    deleted_alert,
    missing_list_key_alert,
    tell_once,
    tell_what_holds,
    tell_would_delete,
)
from ava.entries.file_store import FileStore
from ava.metadata.records import Owner
from ava.metadata.vocabulary import ApprovalStatus, OwnerKind
from ava.plans.plans_switch import note_plans_switch
from ava.plans.unpaid import FROZEN_FOR
from ava.plans.unpaid_decision import UnpaidStep, unpaid_decision
from ava.plans.unpaid_facts import unpaid_facts
from ava.request.gates import not_pending

log: Final = logging.getLogger(__name__)
# As many as people's own (owners.py), for the same reason: a mistake can't empty Yosan.
MAX_UNPAID_DELETIONS_PER_DAY: Final = 2


@dataclass(frozen=True)
class UnpaidSwitches:
    """The two settings the job obeys."""

    plans_start_on: date | None  # AVA_PLANS_START_ON; None: plans are off, so nobody is unpaid
    is_deletion_on: bool  # AVA_UNPAID_DELETION_ON


@dataclass(frozen=True)
class UnpaidRun:
    """What one run did."""

    deleted: int = 0
    # Due, but left for tomorrow: by the cap, by an error, or while the switch is off.
    waiting: int = 0


@dataclass(frozen=True)
class _Deleted:
    """What a deletion leaves to do once it commits."""

    files: OwnerFiles
    emptied_businesses: list[uuid.UUID]  # the person was their last member


@dataclass(frozen=True)
class UnpaidJob:
    """One day's run: when, on what, and who hears of it."""

    owner_engine: AsyncEngine  # Yosan's own login can't delete anybody
    now: datetime
    files: FileStore
    switches: UnpaidSwitches
    send: SendAlert  # to the admin; no alert names anyone
    lists: DeletionLists  # without its `free_month`, nobody is deleted


async def delete_unpaid_accounts(job: UnpaidJob) -> UnpaidRun:
    """Deletes who is due, up to the day's cap, and tells the admin what stays and why."""
    starts_on = job.switches.plans_start_on
    is_day_right = await is_start_day_right(job.owner_engine, starts_on, job.now, job.send)
    async with job.owner_engine.begin() as connection:  # also while off, or it goes unseen
        await note_plans_switch(connection, starts_on, job.now)
    if starts_on is None or not is_day_right:
        return UnpaidRun()
    checked = await _checked_accounts(job, starts_on)
    due = [each for each in checked if each.decision.step == UnpaidStep.DELETE]
    if not job.switches.is_deletion_on:
        await tell_would_delete(job.owner_engine, due, job.now, job.send)
        run = UnpaidRun(waiting=len(due))
    elif job.lists.free_month is None and due:
        job.send(missing_list_key_alert(len(due)))
        run = UnpaidRun(waiting=len(due))
    else:
        run = await _delete_due(job, starts_on, due)
    is_deletion_on = job.switches.is_deletion_on
    await tell_what_holds(job.owner_engine, checked, job.now, is_deletion_on, job.send)
    return run


async def _checked_accounts(job: UnpaidJob, starts_on: date) -> list[CheckedAccount]:
    """Everyone unpaid, with today's decision, the longest overdue first."""
    async with job.owner_engine.connect() as connection:
        people = list(await connection.scalars(_people_to_check(job.now)))
    checked: list[CheckedAccount] = []
    for user_id in people:
        try:
            account = await _checked(job, user_id, starts_on)
        except Exception as error:  # whatever it is, the others must not wait for it
            # The plan's end couldn't be read, so the day plans started stands in for it.
            await _report_failure(job, NotedAccount(user_id, starts_on), error)
            continue
        if account is not None:
            checked.append(account)
    return sorted(checked, key=lambda account: account.decision.deletes_on or date.max)


async def _checked(job: UnpaidJob, user_id: uuid.UUID, starts_on: date) -> CheckedAccount | None:
    """None: they aren't unpaid. A connection each, as an error spoils the one it is on."""
    async with job.owner_engine.connect() as connection:
        facts = await unpaid_facts(connection, user_id, job.now, starts_on)
    plan = facts.plan
    if plan is None or plan.reason != "unpaid" or plan.ends_on is None:
        return None
    return CheckedAccount(user_id, plan.ends_on, plan.today, unpaid_decision(facts))


async def _report_failure(job: UnpaidJob, account: NotedAccount, error: Exception) -> None:
    """The kind of error only: its text can hold what the person wrote."""
    log.warning("unpaid_account_failed error_type=%s", type(error).__name__)
    await tell_once(job.owner_engine, account, UnpaidNote.TOLD_FAILED, job.now, job.send)


def _people_to_check(now: datetime) -> Select[uuid.UUID]:
    """Wider than who is unpaid: the plan decides that. Test users, people not let in or
    blocked, and people whose deletion is already on its way are never looked at."""
    return select(users.c.user_id).where(
        users.c.approval_status == ApprovalStatus.APPROVED,
        users.c.is_test_user.is_(False),
        users.c.created_at <= now - FROZEN_FOR,
        not_pending(OwnerKind.USER, users.c.user_id),
    )


async def _delete_due(job: UnpaidJob, starts_on: date, due: list[CheckedAccount]) -> UnpaidRun:
    async with job.owner_engine.connect() as connection:
        deleted_before = await unpaid_deleted_on(connection, job.now.date())
    room = MAX_UNPAID_DELETIONS_PER_DAY - deleted_before
    deleted = tried = failed = 0
    for account in due:
        if deleted >= room:
            break
        tried += 1
        try:
            gone = await _delete_if_still_due(job, account.user_id, starts_on)
        except Exception as error:  # rolled back; the ones behind it must not wait for it
            failed += 1
            await _report_failure(job, account, error)
            continue
        if gone is None:
            continue  # paid, or sent a proof, since the list was read: no room used
        deleted += 1
        await remove_files(job.files, gone.files)
        waiting = max(0, len(due) - tried - (room - deleted)) + failed
        job.send(deleted_alert(account.user_id, gone.emptied_businesses, waiting))
    return UnpaidRun(deleted, len(due) - tried + failed)


async def _delete_if_still_due(
    job: UnpaidJob, user_id: uuid.UUID, starts_on: date
) -> _Deleted | None:
    """Reads everything again with the person locked, and deletes them only if the answer is
    still yes. None: it isn't, or they are gone or on their way out already."""
    async with job.owner_engine.begin() as connection:
        await connection.execute(
            select(users.c.user_id).where(users.c.user_id == user_id).with_for_update()
        )
        # A statement of its own, after the lock: it sees what was committed while waiting.
        theirs = _people_to_check(job.now).where(users.c.user_id == user_id)
        if await connection.scalar(theirs) is None:
            return None
        decision = unpaid_decision(await unpaid_facts(connection, user_id, job.now, starts_on))
        if decision.step != UnpaidStep.DELETE:
            return None
        emptied = await _businesses_left_empty(connection, user_id)
        owner = Owner(kind=OwnerKind.USER, owner_id=user_id)
        left = await delete_owner_in(connection, owner, job.now, job.lists)
        await count_unpaid_deletion(connection, job.now.date())
    return _Deleted(left, emptied)


async def _businesses_left_empty(
    connection: AsyncConnection, user_id: uuid.UUID
) -> list[uuid.UUID]:
    """The businesses nobody else is in. They stay, as after /delete; the admin is told."""
    others = memberships.alias("other_members")
    has_others = exists().where(
        others.c.business_id == memberships.c.business_id, others.c.user_id != user_id
    )
    rows = await connection.scalars(
        select(memberships.c.business_id).where(memberships.c.user_id == user_id, ~has_others)
    )
    return list(rows)
