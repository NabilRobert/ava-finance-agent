"""The admin's Freeze (D102, src/ava/people/freezing.py): an approved person's account paused
at their request. Nothing new is recorded and nothing is answered; reading, correcting and
deleting still work; Unfreeze clears it all; Block clears it too."""

import json
import uuid
from datetime import UTC, datetime

import httpx
from sqlalchemy import select, update

from ava.content.tables import users
from ava.metadata.vocabulary import ApprovalStatus

from ...conftest import Databases
from ...support.ava_client import CALLER_KEY, add_person, admin_headers, ava_client, headers

REASON = "asked by email on 20 December"


async def _freeze(
    client: httpx.AsyncClient, user_id: uuid.UUID, actor: uuid.UUID | None = None
) -> httpx.Response:
    body = {"reason": REASON, "actor_user_id": None if actor is None else str(actor)}
    return await client.post(
        f"/v1/admin/people/{user_id}/freeze", json=body, headers=admin_headers()
    )


async def _unfreeze(client: httpx.AsyncClient, user_id: uuid.UUID) -> httpx.Response:
    return await client.post(f"/v1/admin/people/{user_id}/unfreeze", headers=admin_headers())


async def _frozen_columns(
    databases: Databases, user_id: uuid.UUID
) -> tuple[datetime | None, str | None]:
    async with databases.owner.connect() as connection:
        row = (
            await connection.execute(
                select(users.c.frozen_at, users.c.frozen_reason).where(users.c.user_id == user_id)
            )
        ).one()
    return row.frozen_at, row.frozen_reason


async def _draft(client: httpx.AsyncClient, user_id: uuid.UUID) -> httpx.Response:
    body = {"user_id": str(user_id), "text": "kopi 35rb"}
    return await client.post("/v1/entries/drafts", json=body, headers=headers())


async def test_a_freeze_keeps_its_time_and_reason_and_unfreeze_clears_both(
    databases: Databases,
) -> None:
    person = await add_person(databases.app)
    async with ava_client(databases.app) as client:
        frozen = await _freeze(client, person)
        again = await _freeze(client, person)
        listed = await client.get("/v1/admin/people", headers=admin_headers())
        assert (await _frozen_columns(databases, person))[1] == REASON
        unfrozen = await _unfreeze(client, person)
        unfrozen_again = await _unfreeze(client, person)
    assert frozen.status_code == 200
    assert frozen.json()["status"] == "frozen"
    assert again.status_code == 409  # already frozen: the first time and reason stay
    [row] = [each for each in listed.json()["people"] if each["user_id"] == str(person)]
    assert row["frozen_reason"] == REASON
    assert row["frozen_at"] is not None
    assert unfrozen.json()["status"] == "unfrozen"
    assert unfrozen_again.status_code == 404
    assert await _frozen_columns(databases, person) == (None, None)


async def test_only_an_approved_person_other_than_the_admin_can_be_frozen(
    databases: Databases,
) -> None:
    waiting = await add_person(databases.app)
    admin = await add_person(databases.app)
    async with databases.owner.begin() as connection:
        await connection.execute(
            update(users)
            .where(users.c.user_id == waiting)
            .values(approval_status=ApprovalStatus.PENDING)
        )
    async with ava_client(databases.app) as client:
        pending = await _freeze(client, waiting)
        own = await _freeze(client, admin, actor=admin)
        too_long = await client.post(
            f"/v1/admin/people/{admin}/freeze", json={"reason": "x" * 201}, headers=admin_headers()
        )
        no_key = await client.post(
            f"/v1/admin/people/{admin}/freeze",
            json={"reason": REASON},
            headers={"X-Caller-Key": CALLER_KEY},
        )
    assert pending.status_code == 409
    assert own.status_code == 409
    assert too_long.status_code == 422
    assert no_key.status_code in (401, 403)
    assert await _frozen_columns(databases, admin) == (None, None)


async def test_a_block_clears_the_freeze(databases: Databases) -> None:
    person = await add_person(databases.app)
    async with ava_client(databases.app) as client:
        await _freeze(client, person)
        blocked = await client.post(f"/v1/admin/people/{person}/block", headers=admin_headers())
    assert blocked.status_code == 200
    assert await _frozen_columns(databases, person) == (None, None)


async def test_a_frozen_person_is_refused_a_new_entry_until_unfrozen(databases: Databases) -> None:
    person = await add_person(databases.app)
    async with ava_client(databases.app) as client:
        await _freeze(client, person)
        refused = await _draft(client, person)
        await _unfreeze(client, person)
        drafted = await _draft(client, person)
    assert refused.status_code == 403
    assert refused.json()["reason"] == "frozen"
    assert drafted.status_code == 200
    assert drafted.json()["status"] == "draft"


async def test_a_frozen_person_gets_no_answer(databases: Databases) -> None:
    person = await add_person(databases.app)
    async with ava_client(databases.app) as client:
        await _freeze(client, person)
        body = {"user_id": str(person), "question": "berapa pengeluaranku bulan ini?"}
        response = await client.post("/v1/questions", json=body, headers=headers())
    final = json.loads(response.text.splitlines()[-1])
    assert final.get("reason") == "frozen"


async def test_a_frozen_person_still_reads_downloads_and_sees_the_pause(
    databases: Databases,
) -> None:
    person = await add_person(databases.app)
    caller = {"X-Caller-Key": CALLER_KEY}
    params = {"user_id": str(person)}
    async with ava_client(databases.app) as client:
        await _freeze(client, person)
        entries = await client.get("/v1/entries", params=params, headers=caller)
        export = await client.get("/v1/exports", params=params, headers=caller)
        account = await client.get(f"/v1/people/{person}/account", headers=caller)
    assert entries.status_code == 200
    assert export.status_code == 200
    assert account.json()["is_frozen"] is True


async def test_freezing_and_unfreezing_say_whom_to_tell(databases: Databases) -> None:
    person = await add_person(databases.app)
    async with databases.owner.begin() as connection:
        await connection.execute(
            update(users)
            .where(users.c.user_id == person)
            .values(telegram_user_id=910000123, language="ja")
        )
    async with ava_client(databases.app) as client:
        frozen = (await _freeze(client, person)).json()
        unfrozen = (await _unfreeze(client, person)).json()
    assert (frozen["telegram_user_id"], frozen["language"]) == (910000123, "ja")
    assert unfrozen["telegram_user_id"] == 910000123
    assert "reason" not in frozen  # the admin's words never go towards the person


async def test_a_frozen_time_is_now(databases: Databases) -> None:
    person = await add_person(databases.app)
    before = datetime.now(UTC)
    async with ava_client(databases.app) as client:
        await _freeze(client, person)
    frozen_at, _ = await _frozen_columns(databases, person)
    assert frozen_at is not None
    assert frozen_at >= before.replace(microsecond=0)
