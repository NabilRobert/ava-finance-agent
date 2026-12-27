"""A kind picked on an update's card is saved with it (D61): the card shows it, so a ✅
that kept the old kind would save something other than what the person saw."""

import uuid

import httpx
from sqlalchemy import select

from ava.content.asset_tables import custom_holding_kinds, holdings
from ava.database.owner_scope import scope_to
from ava.metadata.records import Owner
from ava.metadata.vocabulary import OwnerKind
from ava.notices.assets import NOTICE_VERSION
from ava_client.holding_types import HoldingDraftResponse, HoldingSavedResponse

from ...conftest import Databases
from ...support.ava_client import add_person, ava_client, headers
from ...support.holding_fixtures import NOW, add_stocks

ASSETS_ON = {"is_on": True, "notice_version": NOTICE_VERSION, "channel": "bot"}


async def _person_with_assets(databases: Databases, client: httpx.AsyncClient) -> uuid.UUID:
    user_id = await add_person(databases.app)
    await client.post(f"/v1/people/{user_id}/assets", json=ASSETS_ON, headers=headers())
    return user_id


async def _drafted_and_saved(
    client: httpx.AsyncClient, user_id: uuid.UUID, text: str, picked: dict[str, str]
) -> tuple[HoldingDraftResponse, HoldingSavedResponse]:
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
    client: httpx.AsyncClient, user_id: uuid.UUID, picked: dict[str, str]
) -> tuple[HoldingDraftResponse, HoldingSavedResponse]:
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


async def test_an_update_keeps_the_holding_s_own_kind_without_asking(databases: Databases) -> None:
    async with ava_client(databases.app) as client:
        user_id = await _person_with_assets(databases, client)
        async with databases.app.begin() as connection:
            await scope_to(connection, Owner(kind=OwnerKind.USER, owner_id=user_id))
            await add_stocks(connection, user_id, 25_000_000)  # BBCA, of the own kind Saham
        shown, saved = await _drafted_and_saved(client, user_id, "aset BBCA 30jt", {})

    assert (shown["custom_kind_name"], shown["needs"], saved["status"]) == ("Saham", [], "saved")


async def test_an_update_s_card_shows_the_holding_s_description(databases: Databases) -> None:
    async with ava_client(databases.app) as client:
        user_id = await _person_with_assets(databases, client)
        first = {"kind": "other", "description": "Lukisan nenek"}
        await _drafted_and_saved(client, user_id, "aset lukisan 20jt", first)
        shown, saved = await _drafted_and_saved(client, user_id, "aset lukisan 25jt", {})

    assert (shown["kind"], shown["description"], shown["needs"]) == ("other", "Lukisan nenek", [])
    assert saved["is_update"] is True


async def test_picking_which_holding_starts_the_card_from_that_holding(
    databases: Databases,
) -> None:
    async with ava_client(databases.app) as client:
        user_id = await _person_with_assets(databases, client)
        async with databases.app.begin() as connection:
            await scope_to(connection, Owner(kind=OwnerKind.USER, owner_id=user_id))
            await add_stocks(connection, user_id, 25_000_000)  # BBCA, Saham
            await connection.execute(
                holdings.insert().values(
                    holding_id=uuid.uuid4(),
                    user_id=user_id,
                    side="owned",
                    kind="cash",
                    name="BBCA",
                    unit="IDR",
                    added_on=NOW.date(),
                    created_at=NOW,
                )
            )  # fmt: skip  (a second BBCA, so the person picks which)
        stocks_id = (await _open_ids(databases, user_id))["Saham"]
        shown, saved = await _drafted_and_saved(
            client, user_id, "aset BBCA 30jt", {"holding_id": str(stocks_id)}
        )

    assert (shown["custom_kind_name"], shown["needs"]) == ("Saham", [])
    assert saved["holding_id"] == str(stocks_id)


async def _open_ids(databases: Databases, user_id: uuid.UUID) -> dict[str, uuid.UUID]:
    """Each open holding's id by its own kind's name, or its fixed kind."""
    async with databases.owner.connect() as connection:
        rows = await connection.execute(
            select(holdings.c.holding_id, holdings.c.kind, custom_holding_kinds.c.name)
            .outerjoin(custom_holding_kinds)
            .where(holdings.c.user_id == user_id)
        )
        return {str(row.name or row.kind): row.holding_id for row in rows}
