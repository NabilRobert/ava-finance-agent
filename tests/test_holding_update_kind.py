"""A kind picked on an update's card is saved with it (D61): the card shows it, so a ✅
that kept the old kind would save something other than what the person saw."""

import uuid
from typing import Any

import httpx
from sqlalchemy import select

from ava.content.asset_tables import custom_holding_kinds, holdings
from tests.ava_client import add_person, ava_client, headers
from tests.conftest import Databases
from tests.holding_fixtures import NOW

ASSETS_ON = {"is_on": True, "notice_version": 1, "channel": "bot"}


async def _person_with_assets(databases: Databases, client: httpx.AsyncClient) -> uuid.UUID:
    user_id = await add_person(databases.app)
    await client.post(f"/v1/people/{user_id}/assets", json=ASSETS_ON, headers=headers())
    return user_id


async def _drafted_and_saved(
    client: httpx.AsyncClient, user_id: uuid.UUID, text: str, picked: dict[str, Any]
) -> tuple[dict[str, Any], dict[str, Any]]:
    """A draft of `text`, `picked` chosen on its card (if any), then its ✅."""
    body = {"user_id": str(user_id), "text": text}
    drafted = (await client.post("/v1/holdings/drafts", json=body, headers=headers())).json()
    path = f"/v1/holdings/drafts/{drafted['draft_id']}"
    if picked:
        change = {"user_id": str(user_id), **picked}
        drafted = (await client.patch(path, json=change, headers=headers())).json()
    owner = {"user_id": str(user_id)}
    saved = await client.post(f"{path}/confirm", params=owner, headers=headers())
    return drafted, saved.json()


async def _update_with_kind(
    client: httpx.AsyncClient, user_id: uuid.UUID, picked: dict[str, Any]
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Saves "tabungan 5jt", then updates it to 6jt with `picked` chosen on the card."""
    await _drafted_and_saved(client, user_id, "tabungan 5jt", {})
    return await _drafted_and_saved(client, user_id, "tabungan 6jt", picked)


async def _saved_kind(databases: Databases, holding_id: str) -> tuple[str, uuid.UUID | None]:
    async with databases.owner.connect() as connection:
        row = (
            await connection.execute(
                select(holdings.c.kind, holdings.c.custom_kind_id).where(
                    holdings.c.holding_id == uuid.UUID(holding_id)
                )
            )
        ).one()
    return row.kind, row.custom_kind_id


async def test_a_fixed_kind_picked_on_an_update_is_saved(databases: Databases) -> None:
    async with ava_client(databases.app) as client:
        user_id = await _person_with_assets(databases, client)
        shown, saved = await _update_with_kind(client, user_id, {"kind": "cash"})

    assert (shown["kind"], saved["is_update"]) == ("cash", True)
    assert await _saved_kind(databases, saved["holding_id"]) == ("cash", None)


async def test_an_own_kind_picked_on_an_update_is_saved(databases: Databases) -> None:
    kind_id = uuid.uuid4()
    async with ava_client(databases.app) as client:
        user_id = await _person_with_assets(databases, client)
        async with databases.owner.begin() as connection:
            await connection.execute(
                custom_holding_kinds.insert().values(
                    kind_id=kind_id, user_id=user_id, name="Dana darurat", side="owned",
                    colour="teal", icon="piggy-bank", created_at=NOW,
                )
            )  # fmt: skip
        _, saved = await _update_with_kind(client, user_id, {"custom_kind_id": str(kind_id)})

    assert await _saved_kind(databases, saved["holding_id"]) == ("other", kind_id)
