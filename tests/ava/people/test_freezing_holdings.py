"""Holdings while frozen (D102): a frozen person still sees and corrects their holdings and
kinds, as agreement v8 promises ("read, correct, download or delete"), but a new holding or
a new kind waits for Unfreeze."""

import uuid
from datetime import UTC, datetime

import httpx
from sqlalchemy import update

from ava.content.tables import users

from ...conftest import Databases
from ...support.ava_client import ava_client, headers
from ...support.holding_api import (
    add_holding,
    add_kind,
    holding_path,
    kinds_path,
    person_with_assets,
)


async def _freeze(databases: Databases, user_id: uuid.UUID) -> None:
    async with databases.owner.begin() as connection:
        await connection.execute(
            update(users).where(users.c.user_id == user_id).values(frozen_at=datetime.now(UTC))
        )


async def _ready(databases: Databases, client: httpx.AsyncClient) -> tuple[uuid.UUID, str, str]:
    """A person with one holding and one kind of their own, then frozen."""
    user_id = await person_with_assets(databases, client)
    holding_id = (await add_holding(client, user_id)).json()["holding_id"]
    kind_id = (await add_kind(client, user_id)).json()["kind"]["kind_id"]
    await _freeze(databases, user_id)
    return user_id, holding_id, kind_id


async def test_a_frozen_person_still_sees_their_holdings_and_kinds(databases: Databases) -> None:
    async with ava_client(databases.app) as client:
        user_id, holding_id, _ = await _ready(databases, client)
        holding = await client.get(holding_path(user_id, holding_id), headers=headers())
        kinds = await client.get(kinds_path(user_id), headers=headers())
    assert holding.status_code == 200
    assert kinds.status_code == 200


async def test_a_frozen_person_still_renames_and_deletes_a_kind(databases: Databases) -> None:
    async with ava_client(databases.app) as client:
        user_id, _, kind_id = await _ready(databases, client)
        renamed = await client.patch(
            kinds_path(user_id, f"/{kind_id}"), json={"name": "Reksa dana"}, headers=headers()
        )
        deleted = await client.delete(
            kinds_path(user_id, f"/{kind_id}"), params={"move_to": "other"}, headers=headers()
        )
    assert renamed.status_code == 200
    assert deleted.status_code == 200


async def test_a_frozen_person_still_corrects_a_holding(databases: Databases) -> None:
    async with ava_client(databases.app) as client:
        user_id, holding_id, _ = await _ready(databases, client)
        edited = await client.patch(
            holding_path(user_id, holding_id), json={"name": "kebun"}, headers=headers()
        )
    assert edited.status_code == 200
    assert edited.json()["name"] == "kebun"


async def test_a_frozen_person_adds_no_holding_or_kind(databases: Databases) -> None:
    async with ava_client(databases.app) as client:
        user_id, _, _ = await _ready(databases, client)
        added = await add_holding(client, user_id)
        new_kind = await add_kind(client, user_id, name="Kripto")
    assert [added.status_code, new_kind.status_code] == [403, 403]
    assert added.json()["reason"] == "frozen"
