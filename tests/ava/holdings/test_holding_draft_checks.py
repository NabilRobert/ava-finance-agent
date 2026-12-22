"""Holding drafts that used to save a wrong amount or crash, found in a bug hunt on the
draft and ✅ routes (D55, AS13): each is refused or asked for again now."""

import uuid
from datetime import date, timedelta

import httpx
from sqlalchemy import select, update

from ava.content.asset_tables import holding_amounts, holding_drafts, holdings
from ava_client.holding_types import HoldingDraftReadResponse
from tests.conftest import Databases
from tests.support.ava_client import ava_client, headers
from tests.support.holding_api import (
    GOLD,
    LAND,
    SWITCH_ON,
    add_holding,
    holding_path,
    person_with_assets,
)

UNIT_REFUSED = {"status": "problem", "reason": "unit_not_for_holding"}
DOLLARS = {"side": "owned", "kind": "foreign_currency", "name": "BCA", "unit": "USD"}


async def _draft(
    client: httpx.AsyncClient, user_id: uuid.UUID, text: str
) -> HoldingDraftReadResponse:
    response = await client.post(
        "/v1/holdings/drafts", json={"user_id": str(user_id), "text": text}, headers=headers()
    )
    return response.json()


async def _change(
    client: httpx.AsyncClient, user_id: uuid.UUID, draft_id: str, **change: object
) -> httpx.Response:
    return await client.patch(
        f"/v1/holdings/drafts/{draft_id}",
        json={"user_id": str(user_id), **change},
        headers=headers(),
    )


async def _confirm(client: httpx.AsyncClient, user_id: uuid.UUID, draft_id: str) -> httpx.Response:
    return await client.post(
        f"/v1/holdings/drafts/{draft_id}/confirm",
        params={"user_id": str(user_id)},
        headers=headers(),
    )


async def _amounts(databases: Databases) -> list[int]:
    async with databases.owner.connect() as connection:
        found = await connection.scalars(select(holding_amounts.c.amount_minor))
        return sorted(found.all())


async def test_an_update_in_another_unit_is_refused(databases: Databases) -> None:
    """Gold counted in grams, then "aset antam 3jt" in rupiah: 3,000,000 mg is 3 kg of gold."""
    async with ava_client(databases.app) as client:
        user_id = await person_with_assets(databases, client)
        await add_holding(client, user_id, GOLD, name="Antam")
        drafted = await _draft(client, user_id, "aset antam 3jt")
        await _change(client, user_id, drafted["draft_id"], kind="savings")
        saved = await _confirm(client, user_id, drafted["draft_id"])
    assert drafted["holding_id"] is not None
    assert (saved.status_code, saved.json()) == (409, UNIT_REFUSED)
    assert await _amounts(databases) == [GOLD["amount_minor"]]


async def test_an_update_in_rupiah_to_a_dollar_holding_is_refused(databases: Databases) -> None:
    async with ava_client(databases.app) as client:
        user_id = await person_with_assets(databases, client)
        await add_holding(client, user_id, DOLLARS, amount_minor=10_000)
        drafted = await _draft(client, user_id, "aset bca 5jt")
        await _change(client, user_id, drafted["draft_id"], kind="savings")
        saved = await _confirm(client, user_id, drafted["draft_id"])
    assert (saved.status_code, saved.json()) == (409, UNIT_REFUSED)
    assert await _amounts(databases) == [10_000]


async def test_a_gold_amount_past_bigint_is_asked_for_again(databases: Databases) -> None:
    async with ava_client(databases.app) as client:
        user_id = await person_with_assets(databases, client)
        drafted = await _draft(client, user_id, "aset emas 99999999999999999999 kg")
    assert (drafted.get("status"), drafted.get("needs")) == ("draft", ["amount_minor"])


async def test_a_foreign_amount_past_bigint_is_asked_for_again(databases: Databases) -> None:
    async with ava_client(databases.app) as client:
        user_id = await person_with_assets(databases, client)
        drafted = await _draft(client, user_id, "aset 999999999999999999999 dolar")
    assert (drafted.get("status"), drafted.get("needs")) == ("draft", ["amount_minor"])


async def test_a_draft_confirmed_on_a_later_day_counts_from_that_day(
    databases: Databases,
) -> None:
    """AS13: a holding counts from the day it was added, which is the day of its ✅."""
    async with ava_client(databases.app) as client:
        user_id = await person_with_assets(databases, client)
        drafted = await _draft(client, user_id, "tanah 300jt")
        today = date.fromisoformat(drafted["on_day"])
        async with databases.owner.begin() as connection:
            await connection.execute(
                update(holding_drafts).values(on_day=today - timedelta(days=1))
            )
        await _confirm(client, user_id, drafted["draft_id"])
    async with databases.owner.connect() as connection:
        added_on = await connection.scalar(select(holdings.c.added_on))
        amount_on = await connection.scalar(select(holding_amounts.c.on_day))
    assert (added_on, amount_on) == (today, today)


async def test_a_draft_is_not_changed_while_assets_are_off(databases: Databases) -> None:
    async with ava_client(databases.app) as client:
        user_id = await person_with_assets(databases, client)
        drafted = await _draft(client, user_id, "aset lukisan 20jt")
        off = {**SWITCH_ON, "is_on": False}
        await client.post(f"/v1/people/{user_id}/assets", json=off, headers=headers())
        changed = await _change(client, user_id, drafted["draft_id"], kind="other")
    assert (changed.status_code, changed.json().get("reason")) == (403, "assets_off")


async def test_a_loan_picked_on_an_owned_draft_is_refused(databases: Databases) -> None:
    """An owned loan would add to what the person owns instead of what they owe."""
    async with ava_client(databases.app) as client:
        user_id = await person_with_assets(databases, client)
        drafted = await _draft(client, user_id, "tabungan 5jt")
        picked = await _change(client, user_id, drafted["draft_id"], kind="loan")
    assert (picked.status_code, picked.json().get("detail")) == (422, "kind_not_for_side")


async def test_an_owned_loan_added_from_the_web_is_refused(databases: Databases) -> None:
    async with ava_client(databases.app) as client:
        user_id = await person_with_assets(databases, client)
        added = await add_holding(client, user_id, LAND, kind="loan")
    assert (added.status_code, added.json().get("detail")) == (422, "kind_not_for_side")


async def test_a_saved_holding_changed_to_the_other_sides_kind_is_refused(
    databases: Databases,
) -> None:
    async with ava_client(databases.app) as client:
        user_id = await person_with_assets(databases, client)
        holding_id = (await add_holding(client, user_id, LAND)).json()["holding_id"]
        changed = await client.patch(
            holding_path(user_id, holding_id), json={"kind": "loan"}, headers=headers()
        )
    assert (changed.status_code, changed.json().get("detail")) == (422, "kind_not_for_side")


async def test_owed_picked_on_a_gold_draft_is_refused(databases: Databases) -> None:
    """Gold saved as owed would count as a debt instead of something the person owns."""
    async with ava_client(databases.app) as client:
        user_id = await person_with_assets(databases, client)
        drafted = await _draft(client, user_id, "emas 10 gram")
        picked = await _change(client, user_id, drafted["draft_id"], side="owed")
        await _confirm(client, user_id, drafted["draft_id"])
    async with databases.owner.connect() as connection:
        sides = (await connection.scalars(select(holdings.c.side))).all()
    assert (picked.status_code, picked.json().get("detail")) == (422, "kind_not_for_side")
    assert sides == ["owned"]


async def test_a_draft_whose_side_no_longer_fits_its_kind_is_refused_at_confirm(
    databases: Databases,
) -> None:
    """A draft changed before the side was checked is still refused when ✅ is tapped."""
    async with ava_client(databases.app) as client:
        user_id = await person_with_assets(databases, client)
        drafted = await _draft(client, user_id, "emas 10 gram")
        async with databases.owner.begin() as connection:
            await connection.execute(update(holding_drafts).values(changes={"side": "owed"}))
        confirmed = await _confirm(client, user_id, drafted["draft_id"])
    assert confirmed.json() == {"status": "problem", "reason": "kind_not_for_side"}
