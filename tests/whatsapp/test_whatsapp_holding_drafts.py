"""A holding's draft on WhatsApp (D119) when things go wrong: replaced by an entry and the
other way round (D116), a retried webhook, a restart, two messages at once, a paused account,
assets switched off meanwhile, a question that ran out or is left. All data made up."""

import asyncio
import uuid
from typing import Final

import pytest
from sqlalchemy import insert

from ava.content.asset_tables import holdings
from bot.asset_lines import EN
from bot.replies import LINES
from whatsapp import asset_state
from whatsapp.lines import EN as OWN_EN

from ..conftest import Databases
from ..support.ava_client import admin_headers, headers
from ..support.holding_fixtures import NOW
from ..support.whatsapp_assets import (
    add_two_golds,
    amounts_kept,
    drafted_holdings,
    entry_draft_count,
    saved_holdings,
    someone_with_assets,
)
from ..support.whatsapp_fixtures import new_message_id, text_event
from ..support.whatsapp_talk import Talk, talk

HOLDING: Final = "tabungan bca 15jt"
HOLDING_REPLACED: Final = OWN_EN.draft_replaced.format(draft="tabungan bca · Rp15.000.000")
ENTRY_REPLACED: Final = OWN_EN.draft_replaced.format(draft="kopi · Rp35.000")
MOST_HOLDINGS: Final = 100


async def test_an_entry_after_an_unsaved_holding_says_so_and_ya_saves_the_entry(
    databases: Databases,
) -> None:
    async with talk(databases.app) as chat:
        user_id, lid = await someone_with_assets(databases, chat)
        await chat.say(lid, HOLDING)
        [card] = await chat.say(lid, "kopi 35rb")
        [saved] = await chat.say(lid, "ya")
    assert card.startswith(HOLDING_REPLACED)
    assert "kopi" in saved
    assert await saved_holdings(databases, user_id) == []


async def test_a_holding_after_an_unsaved_entry_says_so_and_ya_saves_the_holding(
    databases: Databases,
) -> None:
    async with talk(databases.app) as chat:
        user_id, lid = await someone_with_assets(databases, chat)
        await chat.say(lid, "kopi 35rb")
        [card] = await chat.say(lid, HOLDING)
        await chat.say(lid, "ya")
    assert card.startswith(ENTRY_REPLACED)
    assert await saved_holdings(databases, user_id) == [("tabungan bca", "savings")]
    assert await entry_draft_count(databases, user_id) == 1  # still a draft, never saved


async def test_a_bare_amount_after_a_holding_names_it_too(databases: Databases) -> None:
    async with talk(databases.app) as chat:
        _, lid = await someone_with_assets(databases, chat)
        await chat.say(lid, HOLDING)
        [asked] = await chat.say(lid, "30000")
    assert asked.startswith(HOLDING_REPLACED)


@pytest.mark.parametrize("ending", ["ya", "batal"])
async def test_a_saved_or_dropped_holding_is_never_called_unsaved(
    databases: Databases, ending: str
) -> None:
    async with talk(databases.app) as chat:
        _, lid = await someone_with_assets(databases, chat)
        await chat.say(lid, HOLDING)
        await chat.say(lid, ending)
        [card] = await chat.say(lid, "kopi 35rb")
    assert not card.startswith(OWN_EN.draft_replaced.partition("{draft}")[0])


async def test_a_ya_sent_twice_saves_one_holding(databases: Databases) -> None:
    async with talk(databases.app) as chat:
        user_id, lid = await someone_with_assets(databases, chat)
        await chat.say(lid, HOLDING)
        yes = text_event(lid, "ya", message_id=new_message_id())
        first, again = await chat.send(yes), await chat.send(yes)
    assert first[0].startswith(EN.saved) and again == []
    assert await amounts_kept(databases, user_id) == [15_000_000]


async def test_a_message_delivered_again_after_a_restart_keeps_its_one_draft(
    databases: Databases,
) -> None:
    event_id = new_message_id()
    async with talk(databases.app) as chat:
        user_id, lid = await someone_with_assets(databases, chat)
        await chat.send(text_event(lid, HOLDING, message_id=event_id))
    async with talk(databases.app) as restarted:  # an empty memory, the same database
        await restarted.send(text_event(lid, HOLDING, message_id=event_id))
        assert len(await drafted_holdings(databases, user_id)) == 1
        await restarted.say(lid, "ya")
    assert await amounts_kept(databases, user_id) == [15_000_000]


async def test_ya_after_a_restart_saves_nothing_it_does_not_remember(
    databases: Databases,
) -> None:
    async with talk(databases.app) as chat:
        user_id, lid = await someone_with_assets(databases, chat)
        await chat.say(lid, HOLDING)
    async with talk(databases.app) as restarted:
        [heard] = await restarted.say(lid, "ya")
    assert not heard.startswith(EN.saved)
    assert await saved_holdings(databases, user_id) == []


async def test_two_holdings_sent_at_once_leave_one_open_and_save_only_it(
    databases: Databases,
) -> None:
    async with talk(databases.app) as chat:
        user_id, lid = await someone_with_assets(databases, chat)
        await asyncio.gather(chat.say(lid, HOLDING), chat.say(lid, "deposito 50jt"))
        await chat.say(lid, "ya")
        await chat.say(lid, "ya")
    assert len(await saved_holdings(databases, user_id)) == 1


async def _pause(chat: Talk, user_id: uuid.UUID) -> None:
    path = f"/v1/admin/people/{user_id}/freeze"
    paused = await chat.ava.post(path, json={"reason": "asked"}, headers=admin_headers())
    assert paused.status_code == 200, paused.text


async def test_a_paused_person_drafts_and_saves_no_holding(databases: Databases) -> None:
    async with talk(databases.app) as chat:
        user_id, lid = await someone_with_assets(databases, chat)
        await chat.say(lid, HOLDING)
        await _pause(chat, user_id)
        refused_save = await chat.say(lid, "ya")
        refused_draft = await chat.say(lid, "deposito 50jt")
    assert LINES["en"].frozen in refused_save and LINES["en"].frozen in refused_draft
    assert await saved_holdings(databases, user_id) == []


@pytest.mark.parametrize("answer", ["ya", "batal"])
async def test_assets_switched_off_on_the_web_meanwhile_saves_nothing(
    databases: Databases, answer: str
) -> None:
    async with talk(databases.app) as chat:
        user_id, lid = await someone_with_assets(databases, chat)
        await chat.say(lid, HOLDING)
        off = {"is_on": False, "notice_version": 1, "channel": "web"}
        await chat.ava.post(f"/v1/people/{user_id}/assets", json=off, headers=headers())
        [heard] = await chat.say(lid, answer)
    assert heard in {EN.assets_off, EN.gone, EN.dropped}
    assert await saved_holdings(databases, user_id) == []


async def test_a_hundred_holdings_are_the_most(databases: Databases) -> None:
    async with talk(databases.app) as chat:
        user_id, lid = await someone_with_assets(databases, chat)
        rows = [
            {
                "holding_id": uuid.uuid4(),
                "user_id": user_id,
                "side": "owned",
                "kind": "savings",
                "name": f"tabungan {number}",
                "unit": "IDR",
                "added_on": NOW.date(),
                "created_at": NOW,
            }
            for number in range(MOST_HOLDINGS)
        ]
        async with databases.owner.begin() as connection:
            await connection.execute(insert(holdings), rows)
        assert await chat.say(lid, HOLDING) == [EN.too_many]


async def test_spending_or_holding_1_is_spending_and_batal_leaves_it(
    databases: Databases,
) -> None:
    async with talk(databases.app) as chat:
        user_id, lid = await someone_with_assets(databases, chat)
        await chat.say(lid, "beli emas 2jt")
        assert await chat.say(lid, "batal") == [EN.dropped]
        assert await entry_draft_count(databases, user_id) == 0
        await chat.say(lid, "beli emas 2jt")
        [card] = await chat.say(lid, "1")
    assert "emas" in card
    assert await entry_draft_count(databases, user_id) == 1
    assert await drafted_holdings(databases, user_id) == []


async def test_a_number_off_the_question_asks_it_again(databases: Databases) -> None:
    async with talk(databases.app) as chat:
        _, lid = await someone_with_assets(databases, chat)
        asked = await chat.say(lid, "beli emas 2jt")
        assert await chat.say(lid, "3") == asked


async def test_a_late_2_after_the_question_drafts_no_holding(
    databases: Databases, monkeypatch: pytest.MonkeyPatch
) -> None:
    async with talk(databases.app) as chat:
        user_id, lid = await someone_with_assets(databases, chat)
        await chat.say(lid, "beli emas 2jt")
        monkeypatch.setattr(asset_state, "ASSET_QUESTION_SECONDS", 0)  # its time is up
        await chat.say(lid, "2")
    assert await drafted_holdings(databases, user_id) == []


async def test_which_holding_takes_no_ya_and_its_number_updates_that_one(
    databases: Databases,
) -> None:
    async with talk(databases.app) as chat:
        user_id, lid = await someone_with_assets(databases, chat)
        await add_two_golds(databases, user_id)
        asked = await chat.say(lid, "emas 12 gram")
        assert await chat.say(lid, "ya") == asked  # saved now, it would be a third "emas"
        assert await chat.say(lid, "3") == asked
        await chat.say(lid, "2")
        [saved] = await chat.say(lid, "ya")
    assert saved.startswith(EN.saved)
    assert len(await saved_holdings(databases, user_id)) == 2
    assert 12_000 in await amounts_kept(databases, user_id)


async def test_a_holding_without_an_amount_is_asked_again_and_saves_nothing(
    databases: Databases,
) -> None:
    async with talk(databases.app) as chat:
        user_id, lid = await someone_with_assets(databases, chat)
        asked = await chat.say(lid, "aset mobil")
        assert await chat.say(lid, "ya") == asked
        assert await chat.say(lid, "ubah") == asked
        assert await chat.say(lid, "batal") == [EN.dropped]
    assert await saved_holdings(databases, user_id) == []


async def test_a_message_to_yosan_while_assets_are_off_drafts_no_holding(
    databases: Databases,
) -> None:
    async with talk(databases.app) as chat:
        user_id, lid = await someone_with_assets(databases, chat, is_on=False)
        for text in (HOLDING, "beli emas 2jt", "hutang budi 100rb"):
            await chat.say(lid, text)
    assert await drafted_holdings(databases, user_id) == []
