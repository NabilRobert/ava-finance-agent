"""Holdings of a person's own kind (D61): stored as `other` with the link, shown with it in
the detail and the worth, refused for the wrong side, someone else's kind or a metal, and
moved when their kind is deleted."""

import uuid

import httpx

from ava_client.holding_types import WorthResponse
from tests.conftest import Databases
from tests.support.ava_client import ava_client, headers
from tests.support.holding_api import (
    GOLD,
    LAND,
    STOCKS,
    add_holding,
    add_kind,
    holding_path,
    kinds_path,
    person_with_assets,
)


async def _person_with_saham(
    databases: Databases, client: httpx.AsyncClient
) -> tuple[uuid.UUID, str]:
    user_id = await person_with_assets(databases, client)
    return user_id, (await add_kind(client, user_id)).json()["kind"]["kind_id"]


async def _worth(client: httpx.AsyncClient, user_id: uuid.UUID) -> WorthResponse:
    return (await client.get(f"/v1/people/{user_id}/worth", headers=headers())).json()


async def test_a_holding_of_a_custom_kind_is_an_other_shown_with_its_kind(
    databases: Databases,
) -> None:
    async with ava_client(databases.app) as client:
        user_id, kind_id = await _person_with_saham(databases, client)
        added = await add_holding(client, user_id, STOCKS, kind="cash", custom_kind_id=kind_id)
        worth = await _worth(client, user_id)
    detail = added.json()
    assert (added.status_code, detail["kind"], detail["custom_kind_id"]) == (201, "other", kind_id)
    assert worth["lines"][0]["custom_kind_id"] == kind_id
    assert [(kind["kind_id"], kind["name"]) for kind in worth["custom_kinds"]] == [
        (kind_id, "Saham Indonesia")
    ]


async def test_a_holding_of_no_custom_kind_reads_null(databases: Databases) -> None:
    async with ava_client(databases.app) as client:
        user_id = await person_with_assets(databases, client)
        detail = (await add_holding(client, user_id, LAND)).json()
        worth = await _worth(client, user_id)
    assert (detail["custom_kind_id"], worth["lines"][0]["custom_kind_id"]) == (None, None)
    assert worth["custom_kinds"] == []


async def test_a_custom_kind_of_the_other_side_is_refused(databases: Databases) -> None:
    async with ava_client(databases.app) as client:
        user_id, kind_id = await _person_with_saham(databases, client)
        refused = await add_holding(client, user_id, STOCKS, side="owed", custom_kind_id=kind_id)
    assert (refused.status_code, refused.json()["detail"]) == (422, "kind_not_for_side")


async def test_another_persons_or_an_unknown_custom_kind_is_refused(databases: Databases) -> None:
    async with ava_client(databases.app) as client:
        _, theirs = await _person_with_saham(databases, client)
        user_id = await person_with_assets(databases, client)
        someone_elses = await add_holding(client, user_id, STOCKS, custom_kind_id=theirs)
        unknown = await add_holding(client, user_id, STOCKS, custom_kind_id=str(uuid.uuid4()))
    assert (someone_elses.status_code, someone_elses.json()["detail"]) == (422, "unknown_kind")
    assert (unknown.status_code, unknown.json()["detail"]) == (422, "unknown_kind")


async def test_a_custom_kind_is_counted_in_a_currency_never_in_grams(databases: Databases) -> None:
    async with ava_client(databases.app) as client:
        user_id, kind_id = await _person_with_saham(databases, client)
        refused = await add_holding(client, user_id, GOLD, custom_kind_id=kind_id)
    assert (refused.status_code, refused.json()["detail"]) == (422, "unit_not_for_kind")


async def test_the_drawer_moves_a_holding_into_a_custom_kind_and_out_to_a_fixed_one(
    databases: Databases,
) -> None:
    async with ava_client(databases.app) as client:
        user_id, kind_id = await _person_with_saham(databases, client)
        holding_id = (await add_holding(client, user_id, LAND)).json()["holding_id"]
        path = holding_path(user_id, holding_id)
        into = await client.patch(path, json={"custom_kind_id": kind_id}, headers=headers())
        out = await client.patch(path, json={"kind": "savings"}, headers=headers())
    assert (into.json()["kind"], into.json()["custom_kind_id"]) == ("other", kind_id)
    assert (out.json()["kind"], out.json()["custom_kind_id"]) == ("savings", None)


async def test_the_drawer_refuses_a_custom_kind_of_the_other_side(databases: Databases) -> None:
    async with ava_client(databases.app) as client:
        user_id = await person_with_assets(databases, client)
        owed = (await add_kind(client, user_id, name="kartu kredit", side="owed")).json()
        holding_id = (await add_holding(client, user_id, LAND)).json()["holding_id"]
        refused = await client.patch(
            holding_path(user_id, holding_id),
            json={"custom_kind_id": owed["kind"]["kind_id"]},
            headers=headers(),
        )
    assert (refused.status_code, refused.json()["detail"]) == (422, "kind_not_for_side")


async def _delete_kind(
    client: httpx.AsyncClient, user_id: uuid.UUID, kind_id: str, move_to: str
) -> httpx.Response:
    path = kinds_path(user_id, f"/{kind_id}")
    return await client.delete(path, params={"move_to": move_to}, headers=headers())


async def test_deleting_a_kind_moves_its_open_and_closed_holdings_to_a_fixed_kind(
    databases: Databases,
) -> None:
    async with ava_client(databases.app) as client:
        user_id, kind_id = await _person_with_saham(databases, client)
        closed = (await add_holding(client, user_id, STOCKS, custom_kind_id=kind_id)).json()
        await client.post(
            holding_path(user_id, closed["holding_id"], "/close"),
            json={"closed_on": closed["added_on"]},
            headers=headers(),
        )
        open_one = (await add_holding(client, user_id, STOCKS, custom_kind_id=kind_id)).json()
        deleted = await _delete_kind(client, user_id, kind_id, "savings")
        moved = await client.get(holding_path(user_id, open_one["holding_id"]), headers=headers())
        listed = (await client.get(kinds_path(user_id), headers=headers())).json()
    assert (deleted.status_code, deleted.json()) == (200, {"moved": 2})
    assert (moved.json()["kind"], moved.json()["custom_kind_id"]) == ("savings", None)
    assert listed["custom"] == []


async def test_deleting_a_kind_can_move_its_holdings_to_another_of_the_persons_kinds(
    databases: Databases,
) -> None:
    async with ava_client(databases.app) as client:
        user_id, kind_id = await _person_with_saham(databases, client)
        other_id = (await add_kind(client, user_id, name="investasi")).json()["kind"]["kind_id"]
        added = (await add_holding(client, user_id, STOCKS, custom_kind_id=kind_id)).json()
        await _delete_kind(client, user_id, kind_id, other_id)
        moved = await client.get(holding_path(user_id, added["holding_id"]), headers=headers())
    assert (moved.json()["kind"], moved.json()["custom_kind_id"]) == ("other", other_id)


async def test_a_move_to_a_priced_kind_another_side_or_itself_is_refused_and_keeps_all(
    databases: Databases,
) -> None:
    async with ava_client(databases.app) as client:
        user_id, kind_id = await _person_with_saham(databases, client)
        owed = (await add_kind(client, user_id, name="kartu kredit", side="owed")).json()
        await add_holding(client, user_id, STOCKS, custom_kind_id=kind_id)
        targets = ("gold", "loan", owed["kind"]["kind_id"], kind_id, "nothing")
        refused = [await _delete_kind(client, user_id, kind_id, target) for target in targets]
        listed = (await client.get(kinds_path(user_id), headers=headers())).json()
    assert {(each.status_code, each.json()["detail"]) for each in refused} == {
        (422, "move_to_not_fitting")
    }
    assert sorted(each["holding_count"] for each in listed["custom"]) == [0, 1]
