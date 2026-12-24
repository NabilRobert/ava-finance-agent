"""Liquid choices (D103): a person can say an owned fixed kind is liquid or not, and can say it
of one holding, which comes first. Bonds are a fixed kind, liquid unless they say otherwise.
What is owed is never liquid, whatever is sent."""

import uuid
from datetime import date

import httpx
import pytest

from ava.holdings.worth import Holding, is_liquid
from ava.metadata.vocabulary import HoldingKind, HoldingSide
from ava.parsing.holdings import HoldingRead, read_holding

from ...conftest import Databases
from ...support.ava_client import ava_client, headers
from ...support.holding_api import LAND, add_holding, holding_path, kinds_path, person_with_assets

LOAN = {"side": "owed", "kind": "loan", "name": "kpr", "unit": "IDR", "amount_minor": 900}


def _held(
    kind: HoldingKind,
    side: HoldingSide = HoldingSide.OWNED,
    is_kind_liquid: bool | None = None,
    is_liquid_chosen: bool | None = None,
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
        amounts=[(date(2026, 1, 1), 100)],
        is_kind_liquid=is_kind_liquid,
        is_liquid_chosen=is_liquid_chosen,
    )


def test_bonds_are_liquid_unless_the_person_says_otherwise() -> None:
    assert is_liquid(_held(HoldingKind.BONDS))
    assert not is_liquid(_held(HoldingKind.BONDS, is_kind_liquid=False))


def test_a_holdings_own_answer_comes_before_its_kinds() -> None:
    assert is_liquid(_held(HoldingKind.PROPERTY, is_kind_liquid=False, is_liquid_chosen=True))
    assert not is_liquid(_held(HoldingKind.CASH, is_kind_liquid=True, is_liquid_chosen=False))


def test_what_is_owed_is_never_liquid_whatever_was_chosen() -> None:
    assert not is_liquid(_held(HoldingKind.OTHER, HoldingSide.OWED, True, True))


@pytest.mark.parametrize(
    "text", ["obligasi 10jt", "SBN ritel 5 juta", "aset bonds 2000000", "国債 100万円"]
)
def test_a_bond_written_in_chat_is_read_as_bonds(text: str) -> None:
    read = read_holding(text)
    assert isinstance(read, HoldingRead)
    assert read.kind == HoldingKind.BONDS


async def _worth_lines(client: httpx.AsyncClient, user_id: uuid.UUID) -> dict[str, bool]:
    worth = (await client.get(f"/v1/people/{user_id}/worth", headers=headers())).json()
    return {line["name"]: line["is_liquid"] for line in worth["lines"]}


async def test_a_fixed_kinds_answer_moves_its_holdings_and_is_listed(databases: Databases) -> None:
    async with ava_client(databases.app) as client:
        user_id = await person_with_assets(databases, client)
        await add_holding(client, user_id, LAND)
        chosen = await client.put(
            kinds_path(user_id, "/fixed/property"), json={"is_liquid": True}, headers=headers()
        )
        kinds = (await client.get(kinds_path(user_id), headers=headers())).json()
        lines = await _worth_lines(client, user_id)
    assert chosen.json() == {"kind": "property", "is_liquid": True}
    assert kinds["fixed_liquid"]["property"] is True
    assert kinds["fixed_liquid"]["bonds"] is True  # the default, never chosen
    assert lines == {"tanah": True}


async def test_a_loan_has_no_liquid_switch(databases: Databases) -> None:
    async with ava_client(databases.app) as client:
        user_id = await person_with_assets(databases, client)
        refused = await client.put(
            kinds_path(user_id, "/fixed/loan"), json={"is_liquid": True}, headers=headers()
        )
    assert (refused.status_code, refused.json()) == (422, {"detail": "not_owned"})


async def test_one_holding_is_switched_alone_and_null_follows_its_kind_again(
    databases: Databases,
) -> None:
    async with ava_client(databases.app) as client:
        user_id = await person_with_assets(databases, client)
        holding_id = (await add_holding(client, user_id, LAND)).json()["holding_id"]
        path = holding_path(user_id, holding_id)
        switched = await client.patch(path, json={"is_liquid": True}, headers=headers())
        lines_switched = await _worth_lines(client, user_id)
        cleared = await client.patch(path, json={"is_liquid": None}, headers=headers())
        lines_cleared = await _worth_lines(client, user_id)
    assert switched.json()["is_liquid_chosen"] is True
    assert lines_switched == {"tanah": True}
    assert cleared.json()["is_liquid_chosen"] is None
    assert lines_cleared == {"tanah": False}


async def test_an_owed_holding_keeps_no_liquid_answer(databases: Databases) -> None:
    async with ava_client(databases.app) as client:
        user_id = await person_with_assets(databases, client)
        holding_id = (await add_holding(client, user_id, LOAN)).json()["holding_id"]
        changed = await client.patch(
            holding_path(user_id, holding_id), json={"is_liquid": True}, headers=headers()
        )
    assert changed.json()["is_liquid_chosen"] is None
