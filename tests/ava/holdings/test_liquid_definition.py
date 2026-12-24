"""What liquid means (D108): quick to turn into cash without losing much value. A person's own
kind named for stocks or a money-market fund starts liquid when made; any other starts not
liquid; their own answer, when they give one, comes first. A pension fund is Other, so not
liquid."""

import json
from pathlib import Path
from typing import cast

import pytest

from ava.holdings.worth import LIQUID_KIND_NAMES, LIQUID_KINDS, is_liquid_kind_name
from ava.metadata.vocabulary import HoldingKind
from ava.parsing.holdings import HoldingRead, read_holding

from ...conftest import Databases
from ...support.ava_client import ava_client, headers
from ...support.holding_api import kinds_path, person_with_assets

OWNED = {"side": "owned", "colour": "teal", "icon": "trending-up"}
# One table for Yosan and the web's preview; in web/ because Vite reads only its own folder.
NAMES_TABLE = Path(__file__).parents[3] / "web" / "tests" / "liquid_kind_names.json"


def _names_table() -> dict[str, list[str]]:
    """The names both Yosan and the web's preview are checked against (one table, D108)."""
    read: object = json.loads(NAMES_TABLE.read_text(encoding="utf-8"))
    assert isinstance(read, dict)
    table = cast(dict[str, object], read)  # narrowed key by key below
    lists = {key: table[key] for key in ("liquid_names", "starts_liquid", "starts_not_liquid")}
    assert all(isinstance(names, list) for names in lists.values())
    return cast(dict[str, list[str]], lists)


def test_the_shared_table_lists_exactly_the_names_that_start_liquid() -> None:
    assert _names_table()["liquid_names"] == sorted(LIQUID_KIND_NAMES)


@pytest.mark.parametrize("name", _names_table()["starts_liquid"])
def test_a_kind_named_for_stocks_or_a_money_market_fund_starts_liquid(name: str) -> None:
    assert is_liquid_kind_name(name)


@pytest.mark.parametrize("name", _names_table()["starts_not_liquid"])
def test_a_name_that_only_contains_such_a_word_starts_not_liquid(name: str) -> None:
    assert not is_liquid_kind_name(name)


async def test_a_kind_made_without_an_answer_starts_as_its_name_says(
    databases: Databases,
) -> None:
    async with ava_client(databases.app) as client:
        path = kinds_path(await person_with_assets(databases, client))
        made = [
            await client.post(path, json={**OWNED, "name": name}, headers=headers())
            for name in ("rdpu", "Sahamku Warisan")
        ]
    assert [answer.json()["kind"]["is_liquid"] for answer in made] == [True, False]


async def test_the_person_s_answer_comes_before_the_name(databases: Databases) -> None:
    async with ava_client(databases.app) as client:
        path = kinds_path(await person_with_assets(databases, client))
        said_no = {**OWNED, "name": "saham", "is_liquid": False}
        said_yes = {**OWNED, "name": "kripto", "is_liquid": True}
        made = [
            await client.post(path, json=body, headers=headers()) for body in (said_no, said_yes)
        ]
    assert [answer.json()["kind"]["is_liquid"] for answer in made] == [False, True]


async def test_an_owed_kind_named_for_stocks_is_still_never_liquid(databases: Databases) -> None:
    async with ava_client(databases.app) as client:
        path = kinds_path(await person_with_assets(databases, client))
        made = await client.post(
            path, json={**OWNED, "name": "saham", "side": "owed"}, headers=headers()
        )
    assert made.json()["kind"]["is_liquid"] is False


async def test_the_kinds_list_names_what_starts_liquid(databases: Databases) -> None:
    async with ava_client(databases.app) as client:
        user_id = await person_with_assets(databases, client)
        listed = (await client.get(kinds_path(user_id), headers=headers())).json()
    assert "saham" in listed["liquid_names"]
    assert "reksa dana pasar uang" in listed["liquid_names"]


def test_a_pension_fund_is_filed_under_other_so_it_is_not_liquid() -> None:
    read = read_holding("dana pensiun 50jt")
    assert isinstance(read, HoldingRead)
    assert read.kind == HoldingKind.OTHER
    assert HoldingKind.OTHER not in LIQUID_KINDS


@pytest.mark.parametrize(
    ("text", "kind"),
    [
        ("dana haji 20jt", HoldingKind.SAVINGS),
        ("dana pendidikan 30jt", HoldingKind.SAVINGS),
        ("dana darurat 10jt", HoldingKind.SAVINGS),
        ("dana 200rb", HoldingKind.E_WALLET),
    ],
)
def test_savings_goals_named_dana_are_savings_and_dana_alone_is_the_wallet(
    text: str, kind: HoldingKind
) -> None:
    read = read_holding(text)
    assert isinstance(read, HoldingRead)
    assert read.kind == kind


@pytest.mark.parametrize(
    "kind",
    [HoldingKind.E_WALLET, HoldingKind.FOREIGN_CURRENCY, HoldingKind.GOLD, HoldingKind.SILVER],
)
def test_e_wallets_foreign_currency_gold_and_silver_stay_liquid(kind: HoldingKind) -> None:
    assert kind in LIQUID_KINDS
