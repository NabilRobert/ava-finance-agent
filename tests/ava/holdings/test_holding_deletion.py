"""Deleting someone's holdings and only those (D57, AS18): asked for with assets going off at
once, undone within the grace, deleted by the owner job within the cap of 2 a day with an
alert naming no one, kept deleted through a restore, and a reminder the day before."""

import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path

from sqlalchemy import Table, func, insert, select, update

from ava.content.asset_tables import (
    feature_choices,
    holding_amounts,
    holding_deletions,
    holdings,
    kind_liquidity,
)
from ava.content.tables import ledger_entries, users
from ava.database.owner_scope import scope_to
from ava.deletion.owner_jobs import run_deletions
from ava.deletion.owners import delete_owner_now
from ava.deletion.restore_list import export_deleted, plan_reapply, reapply_deleted
from ava.entries.file_store import FileStore
from ava.holdings.deletion import delete_holdings_now
from ava.metadata.records import Owner
from ava.metadata.tables import deletions
from ava.metadata.vocabulary import OwnerKind
from ava.notices.assets import NOTICE_VERSION

from ...conftest import Databases
from ...support.ava_client import add_person, ava_client, headers
from ...support.holding_fixtures import add_gold, deletion_due_in, owner_settings

ON = {"is_on": True, "notice_version": NOTICE_VERSION, "channel": "bot"}


class CollectedAlerts:
    def __init__(self) -> None:
        self.sent: list[str] = []

    def send(self, text: str) -> None:
        self.sent.append(text)


async def _person_with_gold(databases: Databases) -> uuid.UUID:
    user_id = await add_person(databases.app)
    async with databases.app.begin() as connection:
        await scope_to(connection, Owner(kind=OwnerKind.USER, owner_id=user_id))
        await add_gold(connection, user_id, 10_000)
    return user_id


async def _count(databases: Databases, table: Table, user_id: uuid.UUID) -> int:
    async with databases.owner.connect() as connection:
        query = select(func.count()).select_from(table).where(table.c.user_id == user_id)  # type: ignore[attr-defined]
        return await connection.scalar(query) or 0


async def _ask(databases: Databases, user_id: uuid.UUID) -> None:
    async with ava_client(databases.app) as client:
        await client.post(f"/v1/people/{user_id}/assets", json=ON, headers=headers())
        await client.post(f"/v1/people/{user_id}/holdings/deletion", headers=headers())


async def test_asking_switches_assets_off_and_undo_keeps_everything(databases: Databases) -> None:
    user_id = await _person_with_gold(databases)
    await _ask(databases, user_id)
    async with ava_client(databases.app) as client:
        asked = (
            await client.get(f"/v1/people/{user_id}/holdings/deletion", headers=headers())
        ).json()
        is_on = (await client.get(f"/v1/people/{user_id}/assets", headers=headers())).json()[
            "is_on"
        ]
        undone = (
            await client.delete(f"/v1/people/{user_id}/holdings/deletion", headers=headers())
        ).json()
        after = (
            await client.get(f"/v1/people/{user_id}/holdings/deletion", headers=headers())
        ).json()
    assert (asked["count"], asked["delete_after"] is not None, is_on) == (1, True, False)
    assert (undone["cancelled"], after["delete_after"]) == (True, None)
    assert await _count(databases, holdings, user_id) == 1


async def test_the_owner_job_deletes_the_holdings_but_not_the_person(
    databases: Databases, tmp_path: Path
) -> None:
    user_id = await _person_with_gold(databases)
    await _ask(databases, user_id)
    await deletion_due_in(databases.owner, user_id, -timedelta(minutes=1))
    alerts = CollectedAlerts()
    run = await run_deletions(owner_settings(databases.owner, tmp_path), alerts)
    assert run.holdings_deleted == 1
    assert (
        await _count(databases, holdings, user_id),
        await _count(databases, holding_amounts, user_id),
    ) == (0, 0)
    assert await _count(databases, users, user_id) == 1  # the person stays
    assert alerts.sent == [
        f"🗑 Yosan deleted the holdings of a person ({user_id.hex[:6]}), as they asked."
    ]


async def test_the_owner_job_deletes_the_persons_liquid_answers_too(
    databases: Databases, tmp_path: Path
) -> None:
    user_id = await _person_with_gold(databases)
    async with databases.owner.begin() as connection:
        await connection.execute(
            insert(kind_liquidity).values(
                user_id=user_id, kind="gold", is_liquid=False, created_at=datetime.now(UTC)
            )
        )
    await _ask(databases, user_id)
    await deletion_due_in(databases.owner, user_id, -timedelta(minutes=1))
    await run_deletions(owner_settings(databases.owner, tmp_path), CollectedAlerts())
    assert await _count(databases, kind_liquidity, user_id) == 0


async def test_an_undo_after_the_job_listed_the_deletion_keeps_the_holdings(
    databases: Databases,
) -> None:
    """The owner job reads what's due, then deletes each in turn: an Undo in between wins."""
    user_id = await _person_with_gold(databases)
    await _ask(databases, user_id)
    await deletion_due_in(databases.owner, user_id, -timedelta(minutes=1))
    async with ava_client(databases.app) as client:
        undone = await client.delete(f"/v1/people/{user_id}/holdings/deletion", headers=headers())
    assert undone.json() == {"cancelled": True}
    is_deleted = await delete_holdings_now(databases.owner, user_id, datetime.now(UTC))
    assert not is_deleted
    assert await _count(databases, holdings, user_id) == 1


async def test_switching_assets_back_on_undoes_a_pending_deletion(
    databases: Databases, tmp_path: Path
) -> None:
    user_id = await _person_with_gold(databases)
    await _ask(databases, user_id)
    async with ava_client(databases.app) as client:
        await client.post(f"/v1/people/{user_id}/assets", json=ON, headers=headers())
    await deletion_due_in(databases.owner, user_id, -timedelta(minutes=1))
    run = await run_deletions(owner_settings(databases.owner, tmp_path), CollectedAlerts())
    assert run.holdings_deleted == 0
    assert await _count(databases, holdings, user_id) == 1


async def test_holdings_wait_when_the_day_s_cap_is_used(
    databases: Databases, tmp_path: Path
) -> None:
    user_id = await _person_with_gold(databases)
    await _ask(databases, user_id)
    await deletion_due_in(databases.owner, user_id, -timedelta(minutes=1))
    async with databases.owner.begin() as connection:  # two people already deleted today
        for _ in range(2):
            await connection.execute(
                insert(deletions).values(
                    deletion_id=uuid.uuid4(), owner_kind="user", owner_id=uuid.uuid4(),
                    deleted_at=datetime.now(UTC), schema_version=1, updated_at=datetime.now(UTC),
                )
            )  # fmt: skip
    run = await run_deletions(owner_settings(databases.owner, tmp_path), CollectedAlerts())
    assert run.holdings_deleted == 0
    assert await _count(databases, holdings, user_id) == 1


async def test_a_restore_brings_back_no_deleted_holding_but_keeps_new_ones(
    databases: Databases, tmp_path: Path
) -> None:
    user_id = await _person_with_gold(databases)
    await _ask(databases, user_id)
    await deletion_due_in(databases.owner, user_id, -timedelta(minutes=1))
    settings = owner_settings(databases.owner, tmp_path)
    await run_deletions(settings, CollectedAlerts())
    listed = settings.deletion_list.read_text().splitlines()
    async with databases.owner.begin() as connection:  # as if a backup from before came back
        old = await add_gold(connection, user_id, 10_000)
        await connection.execute(
            update(holdings)
            .where(holdings.c.holding_id == old)
            .values(created_at=datetime.now(UTC) - timedelta(days=5))
        )
    async with databases.app.begin() as connection:  # one added since the deletion
        await scope_to(connection, Owner(kind=OwnerKind.USER, owner_id=user_id))
        await add_gold(connection, user_id, 5_000)
        await connection.execute(
            update(holdings)
            .where(holdings.c.holding_id != old)
            .values(created_at=datetime.now(UTC) + timedelta(minutes=1))
        )
    plan = await plan_reapply(databases.owner, settings.deletion_list)
    await reapply_deleted(databases.owner, plan, FileStore(tmp_path))
    # The deletion switched assets off too, which is listed beside it (choice:assets:…).
    assert any(line.startswith(f"holdings:{user_id}:") for line in listed)
    assert len(plan.restored_holdings) == 1
    assert await _count(databases, holdings, user_id) == 1  # the new one stays
    assert await export_deleted(databases.owner, settings.deletion_list) == len(listed)  # no new


async def test_a_reminder_is_due_the_day_before_and_only_once(databases: Databases) -> None:
    user_id = await _person_with_gold(databases)
    await _ask(databases, user_id)
    async with databases.owner.begin() as connection:  # on Telegram
        await connection.execute(
            update(users).where(users.c.user_id == user_id).values(telegram_user_id=4242)
        )
    await deletion_due_in(databases.owner, user_id, timedelta(hours=20))
    async with ava_client(databases.app) as client:
        due = (await client.get("/v1/holdings/deletion-reminders", headers=headers())).json()
        await client.post(f"/v1/holdings/deletion-reminders/{user_id}", headers=headers())
        again = (await client.get("/v1/holdings/deletion-reminders", headers=headers())).json()
    assert [(row["user_id"], row["telegram_user_id"]) for row in due] == [(str(user_id), 4242)]
    assert due[0]["delete_on"] == (datetime.now(UTC) + timedelta(hours=20)).date().isoformat()
    assert again == []
    assert await _count(databases, ledger_entries, user_id) == 0  # nothing else touched


async def test_a_reminder_is_not_due_three_days_ahead(databases: Databases) -> None:
    user_id = await _person_with_gold(databases)
    await _ask(databases, user_id)
    async with databases.owner.begin() as connection:
        await connection.execute(
            update(users).where(users.c.user_id == user_id).values(telegram_user_id=4243)
        )
    async with ava_client(databases.app) as client:
        due = (await client.get("/v1/holdings/deletion-reminders", headers=headers())).json()
    assert due == []


async def test_deleting_the_person_takes_their_holdings_and_choices_too(
    databases: Databases, tmp_path: Path
) -> None:
    user_id = await _person_with_gold(databases)
    await _ask(databases, user_id)  # a choice on, a choice off and a deletion asked
    owner = Owner(kind=OwnerKind.USER, owner_id=user_id)
    await delete_owner_now(databases.owner, owner, datetime.now(UTC), FileStore(tmp_path))
    left = [
        await _count(databases, table, user_id)
        for table in (holdings, holding_amounts, feature_choices, holding_deletions)
    ]
    assert left == [0, 0, 0, 0]
