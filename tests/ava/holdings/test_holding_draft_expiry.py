"""Asset drafts nobody saved or dropped go after 7 days, as entry drafts do (D127). What was
saved stays, and a late ✅ hears that the draft is gone."""

import uuid
from datetime import UTC, datetime, timedelta

import httpx
from sqlalchemy import select, update

from ava.content.asset_tables import holding_amounts, holding_drafts
from ava.deletion.retention import DRAFT_RETENTION, purge_expired

from ...conftest import Databases
from ...support.ava_client import ava_client, headers
from ...support.holding_api import GOLD, add_holding, person_with_assets

PAST_RETENTION = DRAFT_RETENTION + timedelta(hours=1)
WITHIN_RETENTION = DRAFT_RETENTION - timedelta(hours=1)


async def _draft_aged(
    databases: Databases, client: httpx.AsyncClient, user_id: uuid.UUID, text: str, age: timedelta
) -> str:
    """The id of a draft read from `text`, made `age` ago."""
    drafted = await client.post(
        "/v1/holdings/drafts", json={"user_id": str(user_id), "text": text}, headers=headers()
    )
    draft_id: str = drafted.json()["draft_id"]
    async with databases.owner.begin() as connection:
        await connection.execute(
            update(holding_drafts)
            .where(holding_drafts.c.draft_id == uuid.UUID(draft_id))
            .values(created_at=datetime.now(UTC) - age)
        )
    return draft_id


async def _confirm(client: httpx.AsyncClient, user_id: uuid.UUID, draft_id: str) -> object:
    """The status Ava answers a ✅ with."""
    confirmed = await client.post(
        f"/v1/holdings/drafts/{draft_id}/confirm",
        params={"user_id": str(user_id)},
        headers=headers(),
    )
    return confirmed.json()["status"]


async def _drafts_left(databases: Databases) -> list[str]:
    async with databases.owner.connect() as connection:
        left = await connection.scalars(select(holding_drafts.c.draft_id))
        return [str(draft_id) for draft_id in left]


async def test_an_asset_draft_past_7_days_is_purged_and_a_newer_one_stays(
    databases: Databases,
) -> None:
    async with ava_client(databases.app) as client:
        user_id = await person_with_assets(databases, client)
        await _draft_aged(databases, client, user_id, "tanah 300jt", PAST_RETENTION)
        newer = await _draft_aged(databases, client, user_id, "deposito 50jt", WITHIN_RETENTION)
    result = await purge_expired(databases.owner, datetime.now(UTC))
    assert result.holding_drafts == 1
    assert await _drafts_left(databases) == [newer]


async def test_a_tick_on_a_purged_asset_draft_says_it_is_gone(databases: Databases) -> None:
    async with ava_client(databases.app) as client:
        user_id = await person_with_assets(databases, client)
        draft_id = await _draft_aged(databases, client, user_id, "tanah 300jt", PAST_RETENTION)
        await purge_expired(databases.owner, datetime.now(UTC))
        assert await _confirm(client, user_id, draft_id) == "gone"


async def test_purging_an_update_keeps_the_holding_it_was_for(databases: Databases) -> None:
    async with ava_client(databases.app) as client:
        user_id = await person_with_assets(databases, client)
        await add_holding(client, user_id, GOLD, name="Antam")
        await _draft_aged(databases, client, user_id, "aset antam 20 gram", PAST_RETENTION)
        await purge_expired(databases.owner, datetime.now(UTC))
    async with databases.owner.connect() as connection:
        amounts = (await connection.scalars(select(holding_amounts.c.amount_minor))).all()
    assert (await _drafts_left(databases), amounts) == ([], [GOLD["amount_minor"]])


async def test_changing_an_asset_draft_does_not_extend_its_7_days(databases: Databases) -> None:
    """As with an entry draft: the 7 days count from the message that made it."""
    async with ava_client(databases.app) as client:
        user_id = await person_with_assets(databases, client)
        draft_id = await _draft_aged(databases, client, user_id, "tanah 300jt", PAST_RETENTION)
        changed = await client.patch(
            f"/v1/holdings/drafts/{draft_id}",
            json={"user_id": str(user_id), "description": "warisan"},
            headers=headers(),
        )
    await purge_expired(databases.owner, datetime.now(UTC))
    assert (changed.status_code, await _drafts_left(databases)) == (200, [])
