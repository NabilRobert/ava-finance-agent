"""A holding's draft that another draft replaces is dropped in Ava (bug 148). Holding drafts
are kept until saved or dropped (v9), and once replaced no "ya" or "batal" on WhatsApp can
reach one, so it would keep its name and amount for good. All data made up."""

import httpx
import pytest

from ava_client.holdings import Holdings

from ..conftest import Databases
from ..support.whatsapp_assets import drafted_holdings, someone_with_assets
from ..support.whatsapp_talk import talk

HOLDING = "tabungan bca 15jt"
REPLACED_LINE_START = "The draft before this one (tabungan bca"


@pytest.mark.parametrize("next_message", ["kopi 35rb", "30000"])
async def test_a_holding_draft_replaced_by_an_entry_is_dropped_in_ava(
    databases: Databases, next_message: str
) -> None:
    async with talk(databases.app, is_assets_open=True) as chat:
        user_id, lid = await someone_with_assets(databases, chat)
        await chat.say(lid, HOLDING)
        [shown] = await chat.say(lid, next_message)
    assert shown.startswith(REPLACED_LINE_START)
    assert await drafted_holdings(databases, user_id) == []


async def test_a_holding_draft_replaced_by_another_holding_leaves_only_the_new_one(
    databases: Databases,
) -> None:
    async with talk(databases.app, is_assets_open=True) as chat:
        user_id, lid = await someone_with_assets(databases, chat)
        await chat.say(lid, HOLDING)
        await chat.say(lid, "deposito 50jt")
    assert [name for _, _, name, _, _ in await drafted_holdings(databases, user_id)] == ["deposito"]


async def test_a_holding_card_without_an_amount_is_dropped_when_replaced(
    databases: Databases,
) -> None:
    async with talk(databases.app, is_assets_open=True) as chat:
        user_id, lid = await someone_with_assets(databases, chat)
        await chat.say(lid, "aset tabungan bca")
        await chat.say(lid, "kopi 35rb")
    assert await drafted_holdings(databases, user_id) == []


async def test_a_failed_drop_still_shows_the_new_card(
    databases: Databases, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def unreachable(_self: Holdings, _user_id: str, _draft_id: str) -> None:
        raise httpx.ConnectError("Ava is unreachable")

    monkeypatch.setattr(Holdings, "discard", unreachable)
    async with talk(databases.app, is_assets_open=True) as chat:
        user_id, lid = await someone_with_assets(databases, chat)
        await chat.say(lid, HOLDING)
        [shown] = await chat.say(lid, "kopi 35rb")
    assert "kopi" in shown
    assert len(await drafted_holdings(databases, user_id)) == 1  # left there, logged
