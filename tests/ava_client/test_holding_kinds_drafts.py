"""Holding drafts and a person's own kinds (D61): a kind's name in the message picks it, the
card says its name, ✅ saves it, a button changes it, and deleting the kind takes it out of
drafts waiting for ✅."""

import uuid

import httpx

from ava_client.holding_types import HoldingDraftReadResponse, HoldingSavedResponse
from tests.conftest import Databases
from tests.support.ava_client import ava_client, headers
from tests.support.holding_api import add_kind, holding_path, kinds_path, person_with_assets


async def _draft(
    client: httpx.AsyncClient, user_id: uuid.UUID, text: str
) -> HoldingDraftReadResponse:
    body = {"user_id": str(user_id), "text": text}
    return (await client.post("/v1/holdings/drafts", json=body, headers=headers())).json()


async def _change(
    client: httpx.AsyncClient, user_id: uuid.UUID, draft_id: str, **changes: str
) -> httpx.Response:
    body = {"user_id": str(user_id), **changes}
    return await client.patch(f"/v1/holdings/drafts/{draft_id}", json=body, headers=headers())


async def _confirm(
    client: httpx.AsyncClient, user_id: uuid.UUID, draft_id: str
) -> HoldingSavedResponse:
    path = f"/v1/holdings/drafts/{draft_id}/confirm"
    return (await client.post(path, params={"user_id": str(user_id)}, headers=headers())).json()


async def test_a_kinds_name_in_a_message_picks_it_and_the_tick_saves_it(
    databases: Databases,
) -> None:
    async with ava_client(databases.app) as client:
        user_id = await person_with_assets(databases, client)
        kind_id = (await add_kind(client, user_id, name="saham")).json()["kind"]["kind_id"]
        drafted = await _draft(client, user_id, "saham bbca 10jt")
        saved = await _confirm(client, user_id, drafted["draft_id"])
        detail = (
            await client.get(holding_path(user_id, saved["holding_id"]), headers=headers())
        ).json()
    assert (drafted["kind"], drafted["custom_kind_id"], drafted["custom_kind_name"]) == (
        "other",
        kind_id,
        "Saham",
    )
    assert (detail["kind"], detail["custom_kind_id"], detail["unit"]) == ("other", kind_id, "IDR")


async def test_without_a_kind_of_that_name_the_message_is_no_holding(
    databases: Databases,
) -> None:
    async with ava_client(databases.app) as client:
        user_id = await person_with_assets(databases, client)
        drafted = await _draft(client, user_id, "saham bbca 10jt")
    assert drafted["status"] == "not_a_holding"


async def test_picking_a_fixed_kind_on_the_card_clears_the_custom_one(
    databases: Databases,
) -> None:
    async with ava_client(databases.app) as client:
        user_id = await person_with_assets(databases, client)
        await add_kind(client, user_id, name="saham")
        drafted = await _draft(client, user_id, "saham bbca 10jt")
        changed = (await _change(client, user_id, drafted["draft_id"], kind="savings")).json()
    assert (changed["kind"], changed["custom_kind_id"], changed["custom_kind_name"]) == (
        "savings",
        None,
        None,
    )


async def test_picking_a_custom_kind_of_the_other_side_on_the_card_is_refused(
    databases: Databases,
) -> None:
    async with ava_client(databases.app) as client:
        user_id = await person_with_assets(databases, client)
        owed = (await add_kind(client, user_id, name="kartu kredit", side="owed")).json()
        drafted = await _draft(client, user_id, "tabungan 5jt")
        refused = await _change(
            client, user_id, drafted["draft_id"], custom_kind_id=owed["kind"]["kind_id"]
        )
    assert (refused.status_code, refused.json()["detail"]) == (422, "kind_not_for_side")


async def test_deleting_a_kind_takes_it_out_of_a_waiting_draft(databases: Databases) -> None:
    async with ava_client(databases.app) as client:
        user_id = await person_with_assets(databases, client)
        kind_id = (await add_kind(client, user_id, name="saham")).json()["kind"]["kind_id"]
        drafted = await _draft(client, user_id, "saham bbca 10jt")
        await client.delete(
            kinds_path(user_id, f"/{kind_id}"), params={"move_to": "other"}, headers=headers()
        )
        saved = await _confirm(client, user_id, drafted["draft_id"])
        detail = (
            await client.get(holding_path(user_id, saved["holding_id"]), headers=headers())
        ).json()
    assert (detail["kind"], detail["custom_kind_id"]) == ("other", None)


async def test_picking_a_custom_kind_on_a_draft_in_grams_asks_for_the_amount_again(
    databases: Databases,
) -> None:
    async with ava_client(databases.app) as client:
        user_id = await person_with_assets(databases, client)
        kind_id = (await add_kind(client, user_id, name="saham")).json()["kind"]["kind_id"]
        drafted = await _draft(client, user_id, "emas 10 gram")
        changed = await _change(client, user_id, drafted["draft_id"], custom_kind_id=kind_id)
    shown = changed.json()
    assert (shown["unit"], shown["needs"]) == ("IDR", ["amount_minor"])
