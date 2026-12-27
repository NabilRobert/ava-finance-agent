"""Savings written while a person's assets are off (bug 134, D119): both chats ask whether it is
spending or something they own. "Own" shows the notice, and switching on goes on with the same
message. Everyday spending with a holding's word stays an entry. All data made up."""

from collections.abc import AsyncGenerator
from pathlib import Path
from typing import Final

import pytest

from bot.asset_lines import EN
from bot.replies import LINES

from ..conftest import Databases
from ..support.ava_client import admin_headers
from ..support.bot_conversation import talk_to_bot
from ..support.both_chats import BothChats
from ..support.fake_telegram import last_buttons
from ..support.whatsapp_assets import (
    DraftedHolding,
    drafted_holdings,
    entry_draft_count,
    someone_with_assets,
)
from ..support.whatsapp_fixtures import photo_event
from ..support.whatsapp_talk import talk

OWNED: Final[list[tuple[str, DraftedHolding]]] = [
    ("tabungan bca 15jt", ("owned", "savings", "tabungan bca", "IDR", 15_000_000)),
    ("emas 10 gram", ("owned", "gold", "emas", "XAU", 10_000)),
    ("rumah 2m", ("owned", "property", "rumah", "IDR", 2_000_000_000)),
]
EVERYDAY: Final = ["cicilan rumah 3jt", "kpr 5jt", "beli emas 1jt", "kopi 35rb"]


@pytest.fixture
async def chats(databases: Databases, tmp_path: Path) -> AsyncGenerator[BothChats]:
    """An English speaker on each chat, assets off for both but open to switch on."""
    async with (
        talk_to_bot(databases, tmp_path, assets_open=True) as telegram,
        talk(databases.app, is_assets_open=True) as whatsapp,
    ):
        await telegram.agree_and_set_up()
        whatsapp_user, lid = await someone_with_assets(databases, whatsapp, is_on=False)
        yield BothChats(databases, telegram, await telegram.user_id(), whatsapp, whatsapp_user, lid)


@pytest.mark.parametrize(("text", "holding"), OWNED)
async def test_own_shows_the_notice_then_goes_on_with_the_same_message(
    chats: BothChats, text: str, holding: DraftedHolding
) -> None:
    telegram_asks, whatsapp_asks = await chats.say(text)
    assert telegram_asks == EN.spend_or_hold and whatsapp_asks.startswith(EN.spend_or_hold)
    await chats.answer_question(is_holding=True)
    for user_id in chats.people:  # the notice is shown; nothing is drafted under it yet
        assert await drafted_holdings(chats.databases, user_id) == []
    await chats.answer("aonfor:", "ya")
    for user_id in chats.people:
        assert await drafted_holdings(chats.databases, user_id) == [holding]
        assert await entry_draft_count(chats.databases, user_id) == 0


async def test_spending_drafts_the_entry(chats: BothChats) -> None:
    await chats.say("tabungan bca 15jt")
    await chats.answer_question(is_holding=False)
    for user_id in chats.people:
        assert await entry_draft_count(chats.databases, user_id) == 1
        assert await drafted_holdings(chats.databases, user_id) == []


async def test_not_now_after_the_notice_drafts_nothing(chats: BothChats) -> None:
    await chats.say("tabungan bca 15jt")
    await chats.answer_question(is_holding=True)
    assert await chats.answer("aon:0:", "batal") == (EN.not_now_reply, EN.not_now_reply)
    for user_id in chats.people:
        assert await entry_draft_count(chats.databases, user_id) == 0
        assert await drafted_holdings(chats.databases, user_id) == []


@pytest.mark.parametrize("text", EVERYDAY)
async def test_everyday_spending_is_an_entry_without_a_question(
    chats: BothChats, text: str
) -> None:
    await chats.say(text)
    for user_id in chats.people:
        assert await entry_draft_count(chats.databases, user_id) == 1


async def test_a_captioned_photo_stays_an_entry_with_its_photo(chats: BothChats) -> None:
    await chats.telegram.person.send_photo("tabungan bca 15jt")
    await chats.whatsapp.send(photo_event(chats.lid, "tabungan bca 15jt", "image/jpeg"))
    for user_id in chats.people:
        assert await entry_draft_count(chats.databases, user_id) == 1


async def test_a_notice_that_changed_is_shown_again_and_the_message_still_waits(
    chats: BothChats, monkeypatch: pytest.MonkeyPatch
) -> None:
    await chats.say("tabungan bca 15jt")
    await chats.answer_question(is_holding=True)
    monkeypatch.setattr("ava.api.assets.NOTICE_VERSION", 2)
    await chats.answer("aonfor:", "ya")
    for user_id in chats.people:
        assert await drafted_holdings(chats.databases, user_id) == []
    await chats.answer("aonfor:", "ya")
    for user_id in chats.people:
        assert len(await drafted_holdings(chats.databases, user_id)) == 1


async def test_a_paused_person_hears_so_and_nothing_is_drafted(chats: BothChats) -> None:
    await chats.say("tabungan bca 15jt")
    await chats.answer_question(is_holding=True)
    for user_id in chats.people:
        path = f"/v1/admin/people/{user_id}/freeze"
        paused = await chats.whatsapp.ava.post(
            path, json={"reason": "asked"}, headers=admin_headers()
        )
        assert paused.status_code == 200, paused.text
    switch_on = next(b for b in last_buttons(chats.telegram.session) if b.startswith("aonfor:"))
    await chats.telegram.person.tap(switch_on)
    assert LINES["en"].frozen in chats.telegram.seen()
    assert LINES["en"].frozen in await chats.whatsapp.say(chats.lid, "ya")
    for user_id in chats.people:
        assert await drafted_holdings(chats.databases, user_id) == []


async def test_a_second_tap_on_switch_on_drafts_no_second_holding(chats: BothChats) -> None:
    await chats.say("tabungan bca 15jt")
    await chats.answer_question(is_holding=True)
    switch_on = next(b for b in last_buttons(chats.telegram.session) if b.startswith("aonfor:"))
    await chats.telegram.person.tap(switch_on)
    await chats.telegram.person.tap(switch_on)
    assert len(await drafted_holdings(chats.databases, chats.telegram_user)) == 1
