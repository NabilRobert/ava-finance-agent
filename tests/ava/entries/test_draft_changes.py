"""A draft's day and time, and changing a draft before it's saved (draft_changes.py).

A message's own date and time become the draft's; otherwise it's today and now on the
person's clock. A change never saves: the draft comes back as it now reads, and ✅ keeps it
as shown.
"""

import uuid
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import httpx
from sqlalchemy import func, select, update

from ava.content.tables import ledger_entries, users
from tests.conftest import Databases
from tests.support.ava_client import add_person, ava_client, headers
from tests.support.entry_json import EntryDraftJson

JAKARTA = ZoneInfo("Asia/Jakarta")
MINUTES_OF_SLACK = 2  # the draft is made a moment after the test reads the clock


async def _person_in_jakarta(databases: Databases) -> uuid.UUID:
    me = await add_person(databases.app)
    async with databases.owner.begin() as connection:
        await connection.execute(
            update(users).where(users.c.user_id == me).values(time_zone="Asia/Jakarta")
        )
    return me


async def _draft(client: httpx.AsyncClient, user_id: uuid.UUID, text: str) -> EntryDraftJson:
    body = {"user_id": str(user_id), "text": text}
    return (await client.post("/v1/entries/drafts", json=body, headers=headers())).json()


async def _change(
    client: httpx.AsyncClient, user_id: uuid.UUID, draft_id: str, **fields: object
) -> httpx.Response:
    body = {"user_id": str(user_id), **fields}
    return await client.patch(f"/v1/entries/drafts/{draft_id}", json=body, headers=headers())


async def _confirm(
    client: httpx.AsyncClient, user_id: uuid.UUID, draft_id: str
) -> dict[str, object]:
    path = f"/v1/entries/drafts/{draft_id}/confirm"
    return (await client.post(path, json={"user_id": str(user_id)}, headers=headers())).json()


async def _saved_count(databases: Databases) -> int:
    async with databases.owner.connect() as connection:
        return int(await connection.scalar(select(func.count()).select_from(ledger_entries)) or 0)


async def test_a_draft_takes_the_day_and_time_the_message_writes(databases: Databases) -> None:
    me = await _person_in_jakarta(databases)
    yesterday = datetime.now(JAKARTA).date() - timedelta(days=1)
    async with ava_client(databases.app) as client:
        draft = await _draft(client, me, "nonton doomsday 90rb kemarin jam 19.30")
    assert (draft["transaction_name"], draft["amount_minor"]) == ("doomsday", 90000)
    assert (draft["occurred_on"], draft["occurred_time"]) == (yesterday.isoformat(), "19:30")


async def test_a_message_without_a_day_or_time_is_today_and_now(databases: Databases) -> None:
    me = await _person_in_jakarta(databases)
    before = datetime.now(JAKARTA)
    async with ava_client(databases.app) as client:
        draft = await _draft(client, me, "kopi 25rb")
    occurred_time = draft["occurred_time"]
    assert occurred_time is not None
    hour, minute = (int(part) for part in occurred_time.split(":"))
    drafted_at = before.replace(hour=hour, minute=minute, second=0, microsecond=0)
    assert draft["occurred_on"] == before.date().isoformat()
    assert abs(drafted_at - before.replace(second=0, microsecond=0)) <= timedelta(
        minutes=MINUTES_OF_SLACK
    )


async def test_a_change_comes_back_to_be_confirmed_and_saves_nothing(databases: Databases) -> None:
    me = await _person_in_jakarta(databases)
    async with ava_client(databases.app) as client:
        draft = await _draft(client, me, "nonton bareng 50rb")
        changed = await _change(
            client,
            me,
            draft["draft_id"],
            transaction_name="doomsday",
            category="Makan",
            occurred_on="2026-12-16",
            occurred_time="20:15",
        )
    shown = changed.json()
    assert changed.status_code == 200 and shown["status"] == "draft" and shown["is_changed"]
    assert (shown["transaction_name"], shown["category"]) == ("doomsday", "Makan")
    assert (shown["occurred_on"], shown["occurred_time"]) == ("2026-12-16", "20:15")
    assert await _saved_count(databases) == 0


async def test_saving_a_changed_draft_keeps_every_change(databases: Databases) -> None:
    me = await _person_in_jakarta(databases)
    async with ava_client(databases.app) as client:
        draft = await _draft(client, me, "kopi 25rb")
        await _change(client, me, draft["draft_id"], amount_minor=30000)
        await _change(client, me, draft["draft_id"], occurred_time="08:05")
        saved = await _confirm(client, me, draft["draft_id"])
        listed = await client.get("/v1/entries", params={"user_id": str(me)}, headers=headers())
    assert (saved["amount_minor"], saved["occurred_time"]) == (30000, "08:05")
    [entry] = listed.json()["entries"]
    assert (entry["amount_minor"], entry["occurred_time"]) == (30000, "08:05")


async def test_picking_an_unclear_amount_makes_the_draft_ready_to_save(
    databases: Databases,
) -> None:
    me = await _person_in_jakarta(databases)
    async with ava_client(databases.app) as client:
        draft = await _draft(client, me, "kopi 25")
        changed = await _change(client, me, draft["draft_id"], amount_minor=25000)
    assert draft["status"] == "choose_amount"
    assert changed.json()["status"] == "draft" and changed.json()["amount_minor"] == 25000


async def test_a_change_saving_would_refuse_is_refused(databases: Databases) -> None:
    me = await _person_in_jakarta(databases)
    async with ava_client(databases.app) as client:
        draft = await _draft(client, me, "kopi 25rb")
        unknown = await _change(client, me, draft["draft_id"], category="Kopi")
        too_much = await _change(client, me, draft["draft_id"], amount_minor=10**15)
        blank = await _change(client, me, draft["draft_id"], transaction_name="   ")
    assert (unknown.status_code, unknown.json()["status"]) == (422, "unknown_category")
    assert too_much.status_code == 422
    assert blank.status_code == 422


async def test_nobody_changes_another_persons_draft(databases: Databases) -> None:
    me = await _person_in_jakarta(databases)
    stranger = await add_person(databases.app)
    async with ava_client(databases.app) as client:
        draft = await _draft(client, me, "kopi 25rb")
        refused = await _change(client, stranger, draft["draft_id"], amount_minor=1)
        saved = await _confirm(client, me, draft["draft_id"])
    assert refused.status_code == 404
    assert saved["amount_minor"] == 25000


async def test_a_saved_entry_gets_a_new_time(databases: Databases) -> None:
    me = await _person_in_jakarta(databases)
    async with ava_client(databases.app) as client:
        draft = await _draft(client, me, "kopi 25rb jam 9")
        saved = await _confirm(client, me, draft["draft_id"])
        body = {"user_id": str(me), "occurred_time": "21:40"}
        changed = await client.patch(
            f"/v1/entries/{saved['entry_id']}", json=body, headers=headers()
        )
    assert saved["occurred_time"] == "09:00"
    assert changed.json()["entry"]["occurred_time"] == "21:40"
    assert changed.json()["entry"]["occurred_on"] == saved["occurred_on"]
