"""When an entry was saved and last edited (migration 0024): kept for people to see, in
the list, the "saved" answer and the export, but never sent to the model."""

import csv
import io
import uuid
import zipfile
from datetime import datetime
from typing import cast

import httpx
from sqlalchemy import update

from ava.content.tables import users
from ava.entries.search import EntrySearch
from tests.conftest import Databases
from tests.support.ava_client import CALLER_KEY, add_person, ava_client, headers
from tests.support.entry_json import ListedEntryJson, SavedEntryJson

CALLER = {"X-Caller-Key": CALLER_KEY}
JAKARTA_OFFSET = "+07:00"


async def _saved_kopi(client: httpx.AsyncClient, user_id: uuid.UUID) -> SavedEntryJson:
    body = {"user_id": str(user_id), "text": "kopi 35rb"}
    draft = (await client.post("/v1/entries/drafts", json=body, headers=headers())).json()
    path = f"/v1/entries/drafts/{draft['draft_id']}/confirm"
    saved = await client.post(path, json={"user_id": str(user_id)}, headers=headers())
    return saved.json()


async def _entries(client: httpx.AsyncClient, user_id: uuid.UUID) -> list[ListedEntryJson]:
    params = {"user_id": str(user_id)}
    return (await client.get("/v1/entries", params=params, headers=CALLER)).json()["entries"]


async def test_saving_an_entry_answers_with_its_time_in_the_persons_zone(
    databases: Databases,
) -> None:
    me = await add_person(databases.app)
    async with databases.owner.begin() as connection:
        await connection.execute(
            update(users).where(users.c.user_id == me).values(time_zone="Asia/Jakarta")
        )
    async with ava_client(databases.app) as client:
        saved = await _saved_kopi(client, me)
    assert saved["saved_at"].endswith(JAKARTA_OFFSET)
    assert datetime.fromisoformat(saved["saved_at"]).tzinfo is not None


async def test_a_changed_entry_says_when_it_was_edited(databases: Databases) -> None:
    me = await add_person(databases.app)
    async with ava_client(databases.app) as client:
        saved = await _saved_kopi(client, me)
        [before] = await _entries(client, me)
        body = {"user_id": str(me), "transaction_name": "kopi susu"}
        await client.patch(f"/v1/entries/{saved['entry_id']}", json=body, headers=CALLER)
        [after] = await _entries(client, me)
    assert before["saved_at"] is not None and before["edited_at"] is None
    assert after["edited_at"] is not None and after["saved_at"] == before["saved_at"]


def test_the_model_never_sees_the_timestamps() -> None:
    row: dict[str, object] = {
        "entry_id": uuid.uuid4(),
        "transaction_name": "kopi",
        "saved_at": "x",
        "edited_at": "y",
    }
    entries = cast(list[dict[str, object]], EntrySearch(rows=[row]).as_tool_result()["entries"])
    assert [set(shown) for shown in entries] == [{"entry_id", "transaction_name"}]


async def test_the_export_has_the_times_beside_the_date(databases: Databases) -> None:
    me = await add_person(databases.app)
    async with ava_client(databases.app) as client:
        await _saved_kopi(client, me)
        export = await client.get("/v1/exports", params={"user_id": str(me)}, headers=CALLER)
    archive = zipfile.ZipFile(io.BytesIO(export.content))
    [row] = list(csv.DictReader(io.StringIO(archive.read("catatan.csv").decode())))
    assert list(row)[:4] == ["date", "time", "saved_at", "edited_at"]
    assert row["time"] and row["saved_at"] and not row["edited_at"]
