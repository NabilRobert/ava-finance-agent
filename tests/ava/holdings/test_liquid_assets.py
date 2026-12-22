"""Liquid and non-liquid assets (D95): what is owned splits into what can be spent now or sold
within a few days and the rest. The fixed kinds follow LIQUID_KINDS; a person's own kind
follows their answer, off until they switch it on; what is owed is never liquid."""

import uuid
from datetime import date

from ava.holdings.worth import Holding, worth_on
from ava.metadata.vocabulary import HoldingKind, HoldingSide
from tests.conftest import Databases
from tests.support.ava_client import ava_client, headers
from tests.support.holding_api import (
    LAND,
    SAHAM,
    STOCKS,
    add_holding,
    kinds_path,
    person_with_assets,
)

DAY = date(2026, 12, 21)


def _held(
    kind: HoldingKind,
    value: int,
    side: HoldingSide = HoldingSide.OWNED,
    custom_liquid: bool | None = None,  # None: a fixed kind, not one of the person's own
) -> Holding:
    return Holding(
        holding_id=uuid.uuid4(),
        side=side,
        kind=kind,
        name=kind.value,
        unit="IDR",
        added_on=date(2026, 1, 1),
        closed_on=None,
        yearly_rate_bps=None,
        amounts=[(date(2026, 1, 1), value)],
        custom_kind_id=None if custom_liquid is None else uuid.uuid4(),
        is_custom_kind_liquid=bool(custom_liquid),
    )


def _no_prices(_unit: str, _home: str, _day: date) -> None:
    """Every holding here is in the home currency, so no price is ever asked for."""
    return None


def test_fixed_kinds_split_by_liquid_kinds_and_debts_are_never_liquid() -> None:
    held = [
        _held(HoldingKind.CASH, 100),
        _held(HoldingKind.SAVINGS, 200),
        _held(HoldingKind.E_WALLET, 300),
        _held(HoldingKind.PROPERTY, 4_000),
        _held(HoldingKind.VEHICLE, 5_000),
        _held(HoldingKind.OWED_TO_ME, 600),
        _held(HoldingKind.OTHER, 700),
        _held(HoldingKind.LOAN, 9_000, HoldingSide.OWED),
    ]
    worth = worth_on(held, _no_prices, "IDR", DAY)
    assert (worth.liquid, worth.not_liquid) == (600, 10_300)  # 100+200+300; the rest owned


def test_own_kinds_follow_the_person_s_answer() -> None:
    held = [_held(HoldingKind.OTHER, 1_000, custom_liquid=True), _held(HoldingKind.OTHER, 50)]
    held.append(_held(HoldingKind.OTHER, 20, custom_liquid=False))
    worth = worth_on(held, _no_prices, "IDR", DAY)
    assert (worth.liquid, worth.not_liquid) == (1_000, 70)


async def test_an_owned_kind_is_liquid_only_when_asked_and_an_owed_one_never(
    databases: Databases,
) -> None:
    async with ava_client(databases.app) as client:
        user_id = await person_with_assets(databases, client)
        path = kinds_path(user_id)
        plain = await client.post(path, json=SAHAM, headers=headers())
        liquid = await client.post(
            path, json={**SAHAM, "name": "kripto", "is_liquid": True}, headers=headers()
        )
        debt = {**SAHAM, "name": "paylater", "side": "owed", "is_liquid": True}
        owed = await client.post(path, json=debt, headers=headers())
    assert plain.json()["kind"]["is_liquid"] is False
    assert liquid.json()["kind"]["is_liquid"] is True
    assert owed.json()["kind"]["is_liquid"] is False


async def test_a_change_switches_liquid_and_leaving_it_out_keeps_it(databases: Databases) -> None:
    async with ava_client(databases.app) as client:
        user_id = await person_with_assets(databases, client)
        kind_id = (await client.post(kinds_path(user_id), json=SAHAM, headers=headers())).json()[
            "kind"
        ]["kind_id"]
        path = kinds_path(user_id, f"/{kind_id}")
        switched = await client.patch(path, json={"is_liquid": True}, headers=headers())
        renamed = await client.patch(path, json={"name": "saham BEI"}, headers=headers())
    assert switched.json()["kind"]["is_liquid"] is True
    assert renamed.json()["kind"]["is_liquid"] is True


async def test_the_worth_counts_a_liquid_own_kind_as_liquid(databases: Databases) -> None:
    async with ava_client(databases.app) as client:
        user_id = await person_with_assets(databases, client)
        body = {**SAHAM, "is_liquid": True}
        kind = (await client.post(kinds_path(user_id), json=body, headers=headers())).json()
        await add_holding(client, user_id, STOCKS, custom_kind_id=kind["kind"]["kind_id"])
        await add_holding(client, user_id, LAND)
        worth = (await client.get(f"/v1/people/{user_id}/worth", headers=headers())).json()
    assert (worth["liquid"], worth["not_liquid"]) == (500, 300)  # BBCA liquid, the land not
    by_name = {line["name"]: line["is_liquid"] for line in worth["lines"]}
    assert by_name == {"BBCA": True, "tanah": False}
    assert worth["custom_kinds"][0]["is_liquid"] is True
