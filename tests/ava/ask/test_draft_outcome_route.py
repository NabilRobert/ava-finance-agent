"""GET /v1/chat/drafts/{draft_id} (D116): what became of a draft in the person's own Ask
thread, read without touching it, so WhatsApp only calls a draft unsaved when it is."""

import uuid

import httpx
from sqlalchemy import select

from ava.content.tables import entry_drafts

from ...conftest import Databases
from ...support.ava_client import add_person, ava_client, headers


async def _drafted(client: httpx.AsyncClient, user_id: uuid.UUID, text: str = "kopi 25rb") -> str:
    body = {"user_id": str(user_id), "text": text, "channel": "whatsapp"}
    response = await client.post("/v1/entries/drafts", json=body, headers=headers())
    return str(response.json()["draft_id"])


async def _outcome(client: httpx.AsyncClient, user_id: uuid.UUID, draft_id: str) -> httpx.Response:
    params = {"user_id": str(user_id)}
    return await client.get(f"/v1/chat/drafts/{draft_id}", params=params, headers=headers())


async def test_a_waiting_draft_has_no_outcome_yet(databases: Databases) -> None:
    user_id = await add_person(databases.app)
    async with ava_client(databases.app) as client:
        read = await _outcome(client, user_id, await _drafted(client, user_id))
    assert (read.status_code, read.json()) == (200, {"outcome": None})


async def test_a_draft_saved_elsewhere_reads_as_saved(databases: Databases) -> None:
    user_id = await add_person(databases.app)
    async with ava_client(databases.app) as client:
        draft_id = await _drafted(client, user_id)
        path = f"/v1/entries/drafts/{draft_id}/confirm"
        await client.post(path, json={"user_id": str(user_id)}, headers=headers())
        read = await _outcome(client, user_id, draft_id)
    assert read.json() == {"outcome": "saved"}


async def test_a_draft_turned_down_elsewhere_reads_as_discarded(databases: Databases) -> None:
    user_id = await add_person(databases.app)
    async with ava_client(databases.app) as client:
        draft_id = await _drafted(client, user_id)
        params = {"user_id": str(user_id)}
        await client.delete(f"/v1/entries/drafts/{draft_id}", params=params, headers=headers())
        read = await _outcome(client, user_id, draft_id)
    assert read.json() == {"outcome": "discarded"}


async def test_someone_elses_saved_draft_reads_as_nothing_known(databases: Databases) -> None:
    owner, stranger = await add_person(databases.app), await add_person(databases.app)
    async with ava_client(databases.app) as client:
        draft_id = await _drafted(client, owner)
        path = f"/v1/entries/drafts/{draft_id}/confirm"
        await client.post(path, json={"user_id": str(owner)}, headers=headers())
        read = await _outcome(client, stranger, draft_id)
    assert (read.status_code, read.json()) == (200, {"outcome": None})


async def test_reading_the_outcome_leaves_the_draft_as_it_was(databases: Databases) -> None:
    user_id = await add_person(databases.app)
    async with ava_client(databases.app) as client:
        draft_id = await _drafted(client, user_id)
        async with databases.owner.connect() as connection:
            before = (await connection.execute(select(entry_drafts))).mappings().all()
        await _outcome(client, user_id, draft_id)
        async with databases.owner.connect() as connection:
            after = (await connection.execute(select(entry_drafts))).mappings().all()
        path = f"/v1/entries/drafts/{draft_id}/confirm"
        saved = await client.post(path, json={"user_id": str(user_id)}, headers=headers())
    assert after == before
    assert saved.json()["status"] == "saved"


async def test_an_unknown_caller_is_refused(databases: Databases) -> None:
    user_id = await add_person(databases.app)
    async with ava_client(databases.app) as client:
        draft_id = await _drafted(client, user_id)
        params = {"user_id": str(user_id)}
        read = await client.get(
            f"/v1/chat/drafts/{draft_id}", params=params, headers={"X-Caller-Key": "wrong"}
        )
    assert read.status_code == 401
