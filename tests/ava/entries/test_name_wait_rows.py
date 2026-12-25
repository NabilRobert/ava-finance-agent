"""The rows a bare amount's wait leaves (D112): a timed-out wait goes at the next message,
one person has one wait at most, and the question stays in the Ask thread."""

import asyncio
import uuid
from datetime import timedelta

import httpx
from sqlalchemy import select, update

from ava.content.tables import entry_drafts
from ava.entries.name_wait import NAME_WAIT

from ...conftest import Databases
from ...support.ava_client import add_person, ava_client, headers
from ...support.entry_json import EntryDraftJson


async def _draft(
    client: httpx.AsyncClient, user_id: uuid.UUID, text: str, channel: str | None = None
) -> EntryDraftJson:
    """`channel`: where the message was written, which keeps it in the thread; None: not."""
    body = {"user_id": str(user_id), "text": text}
    if channel is not None:
        body["channel"] = channel
    return (await client.post("/v1/entries/drafts", json=body, headers=headers())).json()


async def _names_kept(databases: Databases) -> list[str]:
    async with databases.owner.connect() as connection:
        return list(await connection.scalars(select(entry_drafts.c.transaction_name)))


async def _time_out_the_wait(databases: Databases) -> None:
    older = entry_drafts.c.created_at - NAME_WAIT - timedelta(minutes=1)
    async with databases.owner.begin() as connection:
        await connection.execute(update(entry_drafts).values(created_at=older))


async def test_a_timed_out_wait_goes_at_the_next_message(databases: Databases) -> None:
    user_id = await add_person(databases.app)
    async with ava_client(databases.app) as client:
        await _draft(client, user_id, "25rb")
        await _time_out_the_wait(databases)
        await _draft(client, user_id, "kopi")
    assert await _names_kept(databases) == []


async def test_a_full_entry_after_a_timed_out_wait_leaves_only_its_own_draft(
    databases: Databases,
) -> None:
    user_id = await add_person(databases.app)
    async with ava_client(databases.app) as client:
        await _draft(client, user_id, "25rb")
        await _time_out_the_wait(databases)
        await _draft(client, user_id, "kopi 35rb")
    assert await _names_kept(databases) == ["kopi"]


async def test_two_bare_amounts_at_once_leave_one_wait(databases: Databases) -> None:
    user_id = await add_person(databases.app)
    async with ava_client(databases.app) as client:
        answers = await asyncio.gather(
            _draft(client, user_id, "25rb"), _draft(client, user_id, "30rb")
        )
    assert [answer["status"] for answer in answers] == ["needs_name", "needs_name"]
    assert await _names_kept(databases) == [""]


async def test_a_bare_amount_and_its_cancelling_stay_in_the_ask_thread(
    databases: Databases,
) -> None:
    user_id = await add_person(databases.app)
    async with ava_client(databases.app) as client:
        await _draft(client, user_id, "25rb", channel="web")
        await _draft(client, user_id, "batal", channel="web")
        params = {"user_id": str(user_id)}
        thread = (await client.get("/v1/chat", params=params, headers=headers())).json()
    kept = [(message["text"], message["reply"]["status"]) for message in thread["messages"]]
    assert kept == [("25rb", "needs_name"), ("batal", "name_cancelled")]
