"""The owner's daily jobs (D38, rules 7 and 8): deletions capped at two a day with an alert
each, Ava's own login unable to delete people, and old rows purged."""

import asyncio
import os
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from sqlalchemy import Table, delete, func, select
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncEngine
from typer.testing import CliRunner

from ava.cli import app as cli_app
from ava.content.tables import (
    entry_drafts,
    idempotency_keys,
    owner_keys,
    users,
    web_signin_tokens,
)
from ava.crypto import owner_data_key
from ava.database.owner_scope import scope_to
from ava.deletion import owners as deletion
from ava.deletion.one_run import DeletionsRunningError, only_deletions_run
from ava.deletion.owner_jobs import deletion_alert, run_deletions
from ava.deletion.owners import (
    GRACE_PERIOD,
    DeletionLists,
    DeletionRun,
    purge_due_deletions,
    request_deletion,
)
from ava.deletion.retention import DRAFT_RETENTION, IDEMPOTENCY_RETENTION, purge_expired
from ava.entries.file_store import FileStore
from ava.metadata.records import Owner
from ava.metadata.vocabulary import EntryDirection, OwnerKind
from ava.plans.unpaid_decision import DayTold
from ava.plans.unpaid_facts import record_day_told
from ava.settings import AvaSettings

from ...conftest import Databases
from ...support.ava_client import MASTER_KEY, add_person
from ...support.plans import person_who_joined
from ...support.unpaid_runs import keep_start_day


class CollectedAlerts:
    def __init__(self) -> None:
        self.sent: list[str] = []

    def send(self, text: str) -> None:
        self.sent.append(text)


async def _people_asking_to_leave(databases: Databases, count: int, asked: datetime) -> None:
    for _ in range(count):
        owner = Owner(kind=OwnerKind.USER, owner_id=await add_person(databases.app))
        async with databases.app.begin() as connection:
            await request_deletion(connection, owner, asked)


async def test_at_most_two_people_are_deleted_a_day(databases: Databases, tmp_path: Path) -> None:
    asked = datetime.now(UTC) - GRACE_PERIOD * 2
    await _people_asking_to_leave(databases, 3, asked)
    today = datetime.now(UTC)
    first = await purge_due_deletions(databases.owner, today, FileStore(tmp_path))
    again = await purge_due_deletions(databases.owner, today, FileStore(tmp_path))
    tomorrow = await purge_due_deletions(
        databases.owner, today + timedelta(days=1), FileStore(tmp_path)
    )
    assert (len(first.deleted), first.still_due) == (2, 1)
    assert (len(again.deleted), again.still_due) == (0, 1)
    assert (len(tomorrow.deleted), tomorrow.still_due) == (1, 0)


async def test_each_deletion_alerts_the_admin_without_naming_anyone(
    databases: Databases, tmp_path: Path
) -> None:
    await _people_asking_to_leave(databases, 3, datetime.now(UTC) - GRACE_PERIOD * 2)
    owner_url = databases.owner.url.render_as_string(hide_password=False)
    list_file = tmp_path / "deletion-list" / "deleted-owners.txt"
    settings = AvaSettings(
        owner_database_url=owner_url, files_dir=tmp_path, deletion_list=list_file
    )
    alerts = CollectedAlerts()
    run = await run_deletions(settings, alerts)
    assert len(alerts.sent) == len(run.deleted) == 2
    assert all("1 more wait for tomorrow" in text for text in alerts.sent)
    assert all(owner.owner_id.hex[:6] in " ".join(alerts.sent) for owner in run.deleted)
    assert len(list_file.read_text().splitlines()) == 2  # copied right after the run


def _settings(databases: Databases, tmp_path: Path) -> AvaSettings:
    owner_url = databases.owner.url.render_as_string(hide_password=False)
    list_file = tmp_path / "deletion-list" / "deleted-owners.txt"
    return AvaSettings(owner_database_url=owner_url, files_dir=tmp_path, deletion_list=list_file)


async def test_a_run_that_fails_midway_still_lists_and_alerts_what_it_deleted(
    databases: Databases, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    await _people_asking_to_leave(databases, 2, datetime.now(UTC) - GRACE_PERIOD * 2)
    real_delete = deletion.delete_owner_if_due
    calls: list[Owner] = []

    async def fails_on_the_second(
        owner_engine: AsyncEngine,
        owner: Owner,
        now: datetime,
        files: FileStore,
        lists: DeletionLists | None = None,
    ) -> bool:
        calls.append(owner)
        if len(calls) == 2:
            raise ConnectionError("the database went away")
        return await real_delete(owner_engine, owner, now, files, lists)

    monkeypatch.setattr(deletion, "delete_owner_if_due", fails_on_the_second)
    settings, alerts = _settings(databases, tmp_path), CollectedAlerts()
    with pytest.raises(ConnectionError):
        await run_deletions(settings, alerts)
    assert settings.deletion_list.read_text() == f"user:{calls[0].owner_id}\n"
    assert len(alerts.sent) == 1 and calls[0].owner_id.hex[:6] in alerts.sent[0]


def test_a_queue_longer_than_a_day_warns_about_the_promise() -> None:
    owner = Owner(kind=OwnerKind.USER, owner_id=uuid.uuid4())
    assert "14-day promise" not in deletion_alert(owner, still_due=2)
    assert "14-day promise" in deletion_alert(owner, still_due=3)


async def test_avas_own_login_cannot_delete_a_person(databases: Databases) -> None:
    person = await add_person(databases.app)
    with pytest.raises(DBAPIError, match="permission denied"):
        async with databases.app.begin() as connection:
            await connection.execute(delete(users).where(users.c.user_id == person))


async def test_avas_own_login_cannot_destroy_a_data_key(databases: Databases) -> None:
    owner = Owner(kind=OwnerKind.USER, owner_id=await add_person(databases.app))
    with pytest.raises(DBAPIError, match="permission denied"):
        async with databases.app.begin() as connection:
            await scope_to(connection, owner)
            await owner_data_key(connection, os.urandom(32), owner)
            await connection.execute(delete(owner_keys))


async def _draft_made(databases: Databases, user_id: uuid.UUID, made: datetime) -> None:
    async with databases.owner.begin() as connection:
        await connection.execute(
            entry_drafts.insert().values(
                draft_id=uuid.uuid4(),
                request_id=uuid.uuid4(),
                user_id=user_id,
                transaction_name="kopi",
                amount_minor=35_000,
                currency="IDR",
                direction=EntryDirection.SPENDING,
                occurred_on=made.date(),
                created_at=made,
            )
        )


async def _count(databases: Databases, table: Table) -> int:
    async with databases.owner.connect() as connection:
        return await connection.scalar(select(func.count()).select_from(table)) or 0  # type: ignore[arg-type]


async def test_the_purge_drops_only_what_outlived_its_use(databases: Databases) -> None:
    now = datetime.now(UTC)
    person = await add_person(databases.app)
    await _draft_made(databases, person, now - DRAFT_RETENTION - timedelta(hours=1))
    await _draft_made(databases, person, now - timedelta(hours=1))
    async with databases.app.begin() as connection:
        for age in (IDEMPOTENCY_RETENTION + timedelta(days=1), timedelta(days=1)):
            await connection.execute(
                idempotency_keys.insert().values(
                    idempotency_key=uuid.uuid4().hex,
                    request_id=uuid.uuid4(),
                    response={},
                    created_at=now - age,
                )
            )
        await connection.execute(
            web_signin_tokens.insert().values(
                user_id=person,
                token_hash="x" * 64,
                expires_at=now - timedelta(minutes=1),
                code_hash="y" * 64,
                tries_left=5,
            )
        )
    result = await purge_expired(databases.owner, now)
    assert (result.drafts, result.idempotency_keys, result.signin_links) == (1, 1, 1)
    assert (await _count(databases, entry_drafts), await _count(databases, idempotency_keys)) == (
        1,
        1,
    )


@pytest.mark.parametrize("is_on", [False, True])
async def test_the_daily_job_deletes_unpaid_accounts_only_with_the_switch_on(
    databases: Databases, tmp_path: Path, is_on: bool
) -> None:
    today = datetime.now(UTC)
    user_id = await person_who_joined(databases, today - timedelta(days=70))
    async with databases.app.begin() as connection:
        warned = today - timedelta(days=8)
        named_day = (today - timedelta(days=1)).date()
        await record_day_told(connection, user_id, DayTold(warned, named_day, True))
    starts_on = (today - timedelta(days=100)).date()
    await keep_start_day(databases, starts_on)
    switched = {
        "unpaid_deletion_on": is_on,
        "plans_start_on": starts_on,
        "master_key": MASTER_KEY,
    }
    settings, alerts = _settings(databases, tmp_path).model_copy(update=switched), CollectedAlerts()
    run = await run_deletions(settings, alerts)
    assert (run.unpaid_deleted, run.unpaid_waiting) == ((1, 0) if is_on else (0, 1))
    assert len(alerts.sent) == 1
    # On the list, so a restored backup can't bring them back.
    assert (user_id.hex in settings.deletion_list.read_text().replace("-", "")) == is_on


def test_deleting_unpaid_accounts_is_off_unless_the_server_says_so() -> None:
    assert AvaSettings().unpaid_deletion_on is False


async def test_a_second_run_at_the_same_time_deletes_nobody(
    databases: Databases, tmp_path: Path
) -> None:
    await _people_asking_to_leave(databases, 1, datetime.now(UTC) - GRACE_PERIOD * 2)
    settings, alerts = _settings(databases, tmp_path), CollectedAlerts()
    async with only_deletions_run(databases.owner):
        with pytest.raises(DeletionsRunningError, match="this one deleted nothing"):
            await run_deletions(settings, alerts)
    assert alerts.sent == []
    assert len((await run_deletions(settings, alerts)).deleted) == 1  # the lock is free again


async def test_two_runs_at_once_stay_within_the_daily_caps(
    databases: Databases, tmp_path: Path
) -> None:
    await _people_asking_to_leave(databases, 4, datetime.now(UTC) - GRACE_PERIOD * 2)
    settings, alerts = _settings(databases, tmp_path), CollectedAlerts()
    runs = [run_deletions(settings, alerts) for _ in range(2)]
    ended = await asyncio.gather(*runs, return_exceptions=True)
    deleted = sum(len(run.deleted) for run in ended if isinstance(run, DeletionRun))
    assert deleted == 2
    assert all(isinstance(run, DeletionRun | DeletionsRunningError) for run in ended)


async def test_a_run_that_failed_lets_the_next_one_go_on(databases: Databases) -> None:
    with pytest.raises(TimeoutError):
        async with only_deletions_run(databases.owner):
            raise TimeoutError("Telegram didn't answer")
    async with only_deletions_run(databases.owner):
        pass


def test_a_second_run_says_so_and_fails(monkeypatch: pytest.MonkeyPatch) -> None:
    async def another_is_going(_settings: AvaSettings) -> DeletionRun:
        raise DeletionsRunningError

    monkeypatch.setattr("ava.cli.run_deletions", another_is_going)
    ended = CliRunner().invoke(cli_app, ["purge-deletions"])
    assert ended.exit_code == 1 and "another purge-deletions run is going" in ended.output
