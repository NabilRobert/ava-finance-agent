"""Holding drafts and the worth over the API (D55, D54, AS7, AS16, AS26): only with assets
on; a ✅ saves a new holding or a new dated amount; a missing kind or amount is asked for."""

import uuid
from decimal import Decimal
from typing import Any

import httpx

from ava.holding_drafts import MAX_HOLDINGS
from ava.metadata.records import Owner
from ava.metadata.vocabulary import OwnerKind
from ava.owner_scope import scope_to
from tests.ava_client import add_person, ava_client, headers
from tests.conftest import Databases
from tests.holding_fixtures import add_gold, add_price

ON = {"is_on": True, "notice_version": 1, "channel": "bot"}


async def _person(databases: Databases, client: httpx.AsyncClient, is_on: bool = True) -> uuid.UUID:
    user_id = await add_person(databases.app)
    if is_on:
        await client.post(f"/v1/people/{user_id}/assets", json=ON, headers=headers())
    return user_id


async def _draft(client: httpx.AsyncClient, user_id: uuid.UUID, text: str) -> dict[str, Any]:
    response = await client.post(
        "/v1/holdings/drafts", json={"user_id": str(user_id), "text": text}, headers=headers()
    )
    return response.json()


async def _confirm(client: httpx.AsyncClient, user_id: uuid.UUID, draft_id: str) -> httpx.Response:
    return await client.post(
        f"/v1/holdings/drafts/{draft_id}/confirm",
        params={"user_id": str(user_id)},
        headers=headers(),
    )


async def test_nothing_is_drafted_or_shown_while_assets_are_off(databases: Databases) -> None:
    async with ava_client(databases.app) as client:
        user_id = await _person(databases, client, is_on=False)
        drafted = await _draft(client, user_id, "emas 10 gram")
        worth = await client.get(f"/v1/people/{user_id}/worth", headers=headers())
    assert (drafted["status"], drafted["reason"]) == ("refused", "assets_off")
    assert (worth.status_code, worth.json()["reason"]) == (403, "assets_off")


async def test_a_message_becomes_a_holding_on_its_tick_and_counts_in_the_worth(
    databases: Databases,
) -> None:
    async with databases.app.begin() as connection:
        await add_price(connection, "XAU", "IDR", Decimal("1600050"))
    async with ava_client(databases.app) as client:
        user_id = await _person(databases, client)
        drafted = await _draft(client, user_id, "emas 10 gram")
        saved = await _confirm(client, user_id, drafted["draft_id"])
        worth = (await client.get(f"/v1/people/{user_id}/worth", headers=headers())).json()
    assert (drafted["kind"], drafted["unit"], drafted["amount_minor"], drafted["needs"]) == (
        "gold",
        "XAU",
        10000,
        [],
    )
    assert saved.json()["status"] == "saved"
    assert (worth["net"], worth["price_credit"]) == (16_000_500, "goldprice.dev")


async def test_the_same_name_updates_the_holding_with_a_new_dated_amount(
    databases: Databases,
) -> None:
    async with ava_client(databases.app) as client:
        user_id = await _person(databases, client)
        first = await _draft(client, user_id, "emas 10 gram")
        await _confirm(client, user_id, first["draft_id"])
        second = await _draft(client, user_id, "emas 12 gram")
        saved = (await _confirm(client, user_id, second["draft_id"])).json()
    assert (second["holding_id"], second["previous_amount_minor"]) == (saved["holding_id"], 10000)
    assert saved["is_update"] is True


async def test_a_missing_kind_is_asked_for_and_saved_once_picked(databases: Databases) -> None:
    async with ava_client(databases.app) as client:
        user_id = await _person(databases, client)
        drafted = await _draft(client, user_id, "aset lukisan 20jt")
        too_early = await _confirm(client, user_id, drafted["draft_id"])
        picked = await client.patch(
            f"/v1/holdings/drafts/{drafted['draft_id']}",
            json={"user_id": str(user_id), "kind": "other"},
            headers=headers(),
        )
        saved = await _confirm(client, user_id, drafted["draft_id"])
    assert drafted["needs"] == ["kind"]
    assert (too_early.status_code, too_early.json()["reason"]) == (409, "needs_kind")
    assert (picked.json()["needs"], saved.json()["status"]) == ([], "saved")


async def test_buying_asks_which_it_is_and_an_entry_is_left_alone(databases: Databases) -> None:
    async with ava_client(databases.app) as client:
        user_id = await _person(databases, client)
        bought = await _draft(client, user_id, "beli emas 2jt")
        eaten = await _draft(client, user_id, "makan 25rb")
    assert (bought["status"], eaten["status"]) == ("ask_kind", "not_a_holding")


async def test_a_second_tap_saves_once(databases: Databases) -> None:
    async with ava_client(databases.app) as client:
        user_id = await _person(databases, client)
        drafted = await _draft(client, user_id, "hutang 2jt")
        first = await _confirm(client, user_id, drafted["draft_id"])
        second = await _confirm(client, user_id, drafted["draft_id"])
    assert (first.json()["status"], second.json()["status"]) == ("saved", "gone")


async def test_a_101st_holding_is_refused(databases: Databases) -> None:
    async with ava_client(databases.app) as client:
        user_id = await _person(databases, client)
        async with databases.app.begin() as connection:
            await scope_to(connection, Owner(kind=OwnerKind.USER, owner_id=user_id))
            for _ in range(MAX_HOLDINGS):
                await add_gold(connection, user_id, 1_000)
        drafted = await _draft(client, user_id, "tanah 300jt")
    assert (drafted["status"], drafted["reason"]) == ("refused", "too_many_holdings")


async def test_a_yearly_rate_is_refused_on_gold_whose_price_already_moves(
    databases: Databases,
) -> None:
    async with ava_client(databases.app) as client:
        user_id = await _person(databases, client)
        drafted = await _draft(client, user_id, "emas 5 gram")
        rated = await client.patch(
            f"/v1/holdings/drafts/{drafted['draft_id']}",
            json={"user_id": str(user_id), "yearly_rate_bps": 800},
            headers=headers(),
        )
    assert (rated.status_code, rated.json()["detail"]) == (422, "rate_on_a_priced_holding")
