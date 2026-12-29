"""The admin's Freeze (D102, src/ava/people/freezing.py): an approved person's account paused
at their request. Nothing new is recorded and nothing is answered; reading, correcting and
deleting still work, and the 90-day purges keep running; Unfreeze clears it all; Block
clears it too."""

import json
import uuid
from datetime import UTC, datetime, timedelta

import httpx
import pytest
from sqlalchemy import select, update

from ava.ask.chat import Exchange, Thread, keep_exchange
from ava.content.chat_tables import ChatChannel, ChatKind
from ava.content.tables import users
from ava.deletion.retention import purge_expired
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


@pytest.mark.usefixtures("japanese_on")  # the saved Japanese is passed on (D154)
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


async def _saved_entry_id(client: httpx.AsyncClient, user_id: uuid.UUID) -> str:
    draft = (await _draft(client, user_id)).json()
    path = f"/v1/entries/drafts/{draft['draft_id']}/confirm"
    saved = await client.post(path, json={"user_id": str(user_id)}, headers=headers())
    return saved.json()["entry_id"]


async def test_a_frozen_person_still_corrects_and_deletes_their_entries(
    databases: Databases,
) -> None:
    person = await add_person(databases.app)
    caller = {"X-Caller-Key": CALLER_KEY}
    async with ava_client(databases.app) as client:
        changed_id = await _saved_entry_id(client, person)
        deleted_id = await _saved_entry_id(client, person)
        await _freeze(client, person)
        changed = await client.patch(
            f"/v1/entries/{changed_id}",
            json={"user_id": str(person), "transaction_name": "kopi susu"},
            headers=caller,
        )
        deleted = await client.delete(
            f"/v1/entries/{deleted_id}", params={"user_id": str(person)}, headers=caller
        )
    assert changed.status_code == 200
    assert changed.json()["entry"]["transaction_name"] == "kopi susu"
    assert deleted.status_code == 200


async def test_the_90_day_purge_still_forgets_a_frozen_persons_chat(
    databases: Databases,
) -> None:
    person = await add_person(databases.app)
    now = datetime.now(UTC)
    thread = Thread(person, None)
    marker = Exchange(ChatKind.TOPIC, ChatChannel.WEB)
    async with databases.app.begin() as connection:
        await keep_exchange(connection, b"k" * 32, thread, marker, now - timedelta(days=91))
    async with ava_client(databases.app) as client:
        await _freeze(client, person)
    result = await purge_expired(databases.owner, now)
    assert result.chat_messages == 1


async def test_a_reason_of_only_spaces_is_refused(databases: Databases) -> None:
    person = await add_person(databases.app)
    async with ava_client(databases.app) as client:
        refused = await client.post(
            f"/v1/admin/people/{person}/freeze", json={"reason": "   "}, headers=admin_headers()
        )
    assert refused.status_code == 422
