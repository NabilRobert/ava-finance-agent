"""What the web's holding routes refuse (slice A3, AS3, AS4, AS13, AS16, AS21, AS26): every
route while assets are off, another person's holding, the 101st, a rate on a priced
holding, a unit that doesn't fit its kind, and a row dated before the holding or later
than today; a new holding is never back-dated."""

import uuid
from datetime import UTC, datetime, timedelta

import httpx
import pytest

from ava.holdings.drafts import MAX_HOLDINGS
from ava.metadata.records import Owner
from ava.metadata.vocabulary import OwnerKind
from ava.owner_scope import scope_to
from tests.conftest import Databases
from tests.support.ava_client import ava_client, headers
from tests.support.holding_api import GOLD, LAND, add_holding, holding_path, person_with_assets
from tests.support.holding_fixtures import add_gold, switch_assets

ROW = "/amounts/{amount_id}"
# Each route of a holding: method, the path after the holding, and a body.
HOLDING_ROUTES: list[tuple[str, str, dict[str, object] | None]] = [
    ("GET", "", None),
    ("PATCH", "", {"name": "emas antam"}),
    ("POST", "/amounts", {"amount_minor": 1}),
    ("PATCH", ROW, {"amount_minor": 1}),
    ("DELETE", ROW, None),
    ("POST", "/close", {"closed_on": "2026-12-01"}),
]


def _days_from_today(days: int) -> str:
    return (datetime.now(UTC) + timedelta(days=days)).date().isoformat()


async def _call(
    client: httpx.AsyncClient, route: tuple[str, str, dict[str, object] | None], path: str
) -> httpx.Response:
    method, _rest, body = route
    return await client.request(method, path, json=body, headers=headers())


async def _gold_of(client: httpx.AsyncClient, user_id: uuid.UUID) -> tuple[str, str]:
    detail = (await add_holding(client, user_id)).json()
    return detail["holding_id"], detail["amounts"][0]["amount_id"]


@pytest.mark.parametrize("route", HOLDING_ROUTES)
async def test_a_holding_route_refuses_while_assets_are_off(
    databases: Databases, route: tuple[str, str, dict[str, object] | None]
) -> None:
    async with ava_client(databases.app) as client:
        user_id = await person_with_assets(databases, client)
        holding_id, amount_id = await _gold_of(client, user_id)
        async with databases.app.begin() as connection:
            await scope_to(connection, Owner(kind=OwnerKind.USER, owner_id=user_id))
            await switch_assets(connection, user_id, is_on=False, at=datetime.now(UTC))
        rest = route[1].format(amount_id=amount_id)
        refused = await _call(client, route, holding_path(user_id, holding_id, rest))
    assert (refused.status_code, refused.json()["reason"]) == (403, "assets_off")


@pytest.mark.parametrize("path", ["/holdings", "/worth/history"])
async def test_adding_and_the_history_refuse_while_assets_are_off(
    databases: Databases, path: str
) -> None:
    async with ava_client(databases.app) as client:
        user_id = await person_with_assets(databases, client, is_on=False)
        method = "POST" if path == "/holdings" else "GET"
        body = GOLD if method == "POST" else None
        refused = await client.request(
            method, f"/v1/people/{user_id}{path}", json=body, headers=headers()
        )
    assert (refused.status_code, refused.json()["reason"]) == (403, "assets_off")


@pytest.mark.parametrize("route", HOLDING_ROUTES)
async def test_another_persons_holding_is_not_found(
    databases: Databases, route: tuple[str, str, dict[str, object] | None]
) -> None:
    async with ava_client(databases.app) as client:
        owner = await person_with_assets(databases, client)
        holding_id, amount_id = await _gold_of(client, owner)
        stranger = await person_with_assets(databases, client)
        rest = route[1].format(amount_id=amount_id)
        missing = await _call(client, route, holding_path(stranger, holding_id, rest))
    assert (missing.status_code, missing.json()["detail"]) == (
        404,
        "no such holding of this person's",
    )


async def test_an_unknown_amount_row_is_not_found(databases: Databases) -> None:
    async with ava_client(databases.app) as client:
        user_id = await person_with_assets(databases, client)
        holding_id, _amount_id = await _gold_of(client, user_id)
        path = holding_path(user_id, holding_id, f"/amounts/{uuid.uuid4()}")
        missing = await client.patch(path, json={"amount_minor": 1}, headers=headers())
    assert missing.status_code == 404


async def test_the_101st_open_holding_is_refused(databases: Databases) -> None:
    async with ava_client(databases.app) as client:
        user_id = await person_with_assets(databases, client)
        async with databases.app.begin() as connection:
            await scope_to(connection, Owner(kind=OwnerKind.USER, owner_id=user_id))
            for _ in range(MAX_HOLDINGS):
                await add_gold(connection, user_id, 1_000)
        refused = await add_holding(client, user_id, LAND)
    assert (refused.status_code, refused.json()["reason"]) == (409, "too_many_holdings")


@pytest.mark.parametrize(
    ("changes", "reason"),
    [
        ({"yearly_rate_bps": 800}, "rate_on_a_priced_holding"),
        ({"unit": "IDR"}, "unit_not_for_kind"),
        ({"unit": "BTC"}, "unknown_unit"),
        ({"purchase_price_minor": 1, "purchase_currency": "XAU"}, "unknown_unit"),
        ({"name": "kartu 4111 1111 1111 1111"}, "sensitive_number"),
        ({"description": "kartu 4111 1111 1111 1111"}, "sensitive_number"),
        ({"on_day": _days_from_today(1)}, "in_the_future"),
        ({"on_day": _days_from_today(-1)}, "back_dated"),
    ],
)
async def test_a_new_holding_that_wont_be_kept_is_refused_with_its_reason(
    databases: Databases, changes: dict[str, object], reason: str
) -> None:
    async with ava_client(databases.app) as client:
        user_id = await person_with_assets(databases, client)
        refused = await add_holding(client, user_id, GOLD, **changes)
    assert (refused.status_code, refused.json()["detail"]) == (422, reason)


async def test_foreign_currency_in_the_home_currency_is_refused(databases: Databases) -> None:
    async with ava_client(databases.app) as client:
        user_id = await person_with_assets(databases, client)
        refused = await add_holding(client, user_id, LAND, kind="foreign_currency")
    assert (refused.status_code, refused.json()["detail"]) == (422, "unit_not_for_kind")


async def test_changing_a_rated_holding_to_a_priced_kind_is_refused(databases: Databases) -> None:
    async with ava_client(databases.app) as client:
        user_id = await person_with_assets(databases, client)
        dollars = await add_holding(client, user_id, LAND, unit="USD", yearly_rate_bps=500)
        path = holding_path(user_id, dollars.json()["holding_id"])
        refused = await client.patch(path, json={"kind": "foreign_currency"}, headers=headers())
    assert (refused.status_code, refused.json()["detail"]) == (422, "rate_on_a_priced_holding")


@pytest.mark.parametrize(("days", "reason"), [(-1, "before_added"), (1, "in_the_future")])
async def test_a_new_amount_outside_the_holdings_days_is_refused(
    databases: Databases, days: int, reason: str
) -> None:
    async with ava_client(databases.app) as client:
        user_id = await person_with_assets(databases, client)
        holding_id, _amount_id = await _gold_of(client, user_id)
        refused = await client.post(
            holding_path(user_id, holding_id, "/amounts"),
            json={"on_day": _days_from_today(days), "amount_minor": 1},
            headers=headers(),
        )
    assert (refused.status_code, refused.json()["detail"]) == (422, reason)


async def test_a_new_amount_on_a_closed_holding_is_refused(databases: Databases) -> None:
    async with ava_client(databases.app) as client:
        user_id = await person_with_assets(databases, client)
        holding_id, _amount_id = await _gold_of(client, user_id)
        today = _days_from_today(0)
        await client.post(
            holding_path(user_id, holding_id, "/close"),
            json={"closed_on": today},
            headers=headers(),
        )
        refused = await client.post(
            holding_path(user_id, holding_id, "/amounts"),
            json={"amount_minor": 1},
            headers=headers(),
        )
    assert (refused.status_code, refused.json()["detail"]) == (422, "holding_closed")


@pytest.mark.parametrize("purchase_on", ["0001-01-01", "1899-12-31", "2101-01-01"])
async def test_a_purchase_day_outside_1900_to_2100_is_refused(
    databases: Databases, purchase_on: str
) -> None:
    """The same days as an entry's: asyncpg would keep 0001-01-01 as -infinity."""
    async with ava_client(databases.app) as client:
        user_id = await person_with_assets(databases, client)
        added = await add_holding(client, user_id, LAND, purchase_on=purchase_on)
        holding_id = (await add_holding(client, user_id, LAND)).json()["holding_id"]
        changed = await client.patch(
            holding_path(user_id, holding_id), json={"purchase_on": purchase_on}, headers=headers()
        )
    assert (added.status_code, changed.status_code) == (422, 422)
