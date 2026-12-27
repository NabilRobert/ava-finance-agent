"""Holding drafts and the worth over the API (D55, D54, AS7, AS16, AS26): only with assets
on; a ✅ saves a new holding or a new dated amount; a missing kind or amount is asked for."""

import uuid
from decimal import Decimal

import httpx

from ava.database.owner_scope import scope_to
from ava.holdings.drafts import MAX_HOLDINGS
from ava.metadata.records import Owner
from ava.metadata.vocabulary import OwnerKind
from ava.notices.assets import NOTICE_VERSION
from ava.request.fields import BIGINT_MAX
from ava_client.holding_types import HoldingDraftReadResponse

from ...conftest import Databases
from ...support.ava_client import add_person, ava_client, headers
from ...support.holding_api import LAND, add_holding
from ...support.holding_fixtures import add_gold, add_price

ON = {"is_on": True, "notice_version": NOTICE_VERSION, "channel": "bot"}


async def _person(databases: Databases, client: httpx.AsyncClient, is_on: bool = True) -> uuid.UUID:
    user_id = await add_person(databases.app)
    if is_on:
        await client.post(f"/v1/people/{user_id}/assets", json=ON, headers=headers())
    return user_id


async def _draft(
    client: httpx.AsyncClient, user_id: uuid.UUID, text: str
) -> HoldingDraftReadResponse:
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
    assert (drafted["status"], drafted.get("reason")) == ("refused", "assets_off")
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
    assert (drafted["status"], drafted.get("reason")) == ("refused", "too_many_holdings")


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


# Bugs found while building slice A3 on these routes: each used to save a bad value or
# crash ✅ with a 500, and is now refused when the draft is changed.


async def test_a_rate_set_before_a_draft_becomes_gold_is_refused(databases: Databases) -> None:
    async with ava_client(databases.app) as client:
        user_id = await _person(databases, client)
        drafted = await _draft(client, user_id, "aset lukisan 20jt")
        path = f"/v1/holdings/drafts/{drafted['draft_id']}"
        body = {"user_id": str(user_id)}
        await client.patch(
            path, json={**body, "kind": "property", "yearly_rate_bps": 800}, headers=headers()
        )
        gold = await client.patch(path, json={**body, "kind": "gold"}, headers=headers())
    assert (gold.status_code, gold.json()["detail"]) == (422, "rate_on_a_priced_holding")


async def test_a_draft_amount_past_bigint_is_refused_before_it_is_kept(
    databases: Databases,
) -> None:
    async with ava_client(databases.app) as client:
        user_id = await _person(databases, client)
        drafted = await _draft(client, user_id, "hutang 2jt")
        too_big = await client.patch(
            f"/v1/holdings/drafts/{drafted['draft_id']}",
            json={"user_id": str(user_id), "amount_minor": BIGINT_MAX + 1},
            headers=headers(),
        )
    assert too_big.status_code == 422


async def test_a_nul_in_a_draft_name_is_refused(databases: Databases) -> None:
    async with ava_client(databases.app) as client:
        user_id = await _person(databases, client)
        drafted = await _draft(client, user_id, "hutang 2jt")
        named = await client.patch(
            f"/v1/holdings/drafts/{drafted['draft_id']}",
            json={"user_id": str(user_id), "name": "hutang\x00budi"},
            headers=headers(),
        )
    assert named.status_code == 422


async def test_a_metal_is_refused_as_a_purchase_currency(databases: Databases) -> None:
    async with ava_client(databases.app) as client:
        user_id = await _person(databases, client)
        drafted = await _draft(client, user_id, "emas 5 gram")
        paid_in_gold = await client.patch(
            f"/v1/holdings/drafts/{drafted['draft_id']}",
            json={"user_id": str(user_id), "unit": "XAU", "purchase_currency": "XAU"},
            headers=headers(),
        )
    assert (paid_in_gold.status_code, paid_in_gold.json()["detail"]) == (422, "unknown_unit")


# A kind picked from the draft's buttons that the unit no longer fits: the unit becomes the
# kind's own and the amount is asked for again, rather than kept and misread.


async def _pick_kind(
    client: httpx.AsyncClient, user_id: uuid.UUID, text: str, kind: str
) -> tuple[HoldingDraftReadResponse, httpx.Response]:
    drafted = await _draft(client, user_id, text)
    picked = await client.patch(
        f"/v1/holdings/drafts/{drafted['draft_id']}",
        json={"user_id": str(user_id), "kind": kind},
        headers=headers(),
    )
    return picked.json(), await _confirm(client, user_id, drafted["draft_id"])


async def test_picking_gold_on_a_rupiah_draft_asks_for_the_grams(databases: Databases) -> None:
    async with ava_client(databases.app) as client:
        user_id = await _person(databases, client)
        shown, confirmed = await _pick_kind(client, user_id, "tabungan 5jt", "gold")
    assert (shown["unit"], shown["needs"]) == ("XAU", ["amount_minor"])
    assert confirmed.json() == {"status": "problem", "reason": "needs_amount"}


async def test_picking_other_on_a_gold_draft_asks_for_a_rupiah_amount(databases: Databases) -> None:
    async with ava_client(databases.app) as client:
        user_id = await _person(databases, client)
        shown, confirmed = await _pick_kind(client, user_id, "emas 10 gram", "other")
    assert (shown["unit"], shown["needs"]) == ("IDR", ["amount_minor"])
    assert confirmed.json() == {"status": "problem", "reason": "needs_amount"}


async def test_picking_a_kind_the_unit_fits_keeps_the_amount(databases: Databases) -> None:
    async with ava_client(databases.app) as client:
        user_id = await _person(databases, client)
        shown, confirmed = await _pick_kind(client, user_id, "tabungan 5jt", "cash")
    assert (shown["unit"], shown["amount_minor"], shown["needs"]) == ("IDR", 5_000_000, [])
    assert confirmed.json()["status"] == "saved"


async def test_a_worth_asked_for_past_2100_is_refused(databases: Databases) -> None:
    """At 50% a year, 8,000 years of growth is past what the sums can hold."""
    async with ava_client(databases.app) as client:
        user_id = await _person(databases, client)
        await add_holding(client, user_id, LAND, yearly_rate_bps=5000)
        far = await client.get(
            f"/v1/people/{user_id}/worth", params={"day": "9999-12-31"}, headers=headers()
        )
        last = await client.get(
            f"/v1/people/{user_id}/worth", params={"day": "2100-12-31"}, headers=headers()
        )
    assert (far.status_code, last.status_code) == (422, 200)
