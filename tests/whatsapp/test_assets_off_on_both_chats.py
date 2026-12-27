"""Savings written while a person's assets are off (bug 134, D119): both chats ask whether it is
spending or something they own. "Own" shows the notice, and switching on goes on with the same
message. Everyday spending with a holding's word stays an entry. All data made up."""

import uuid
from collections.abc import AsyncGenerator
from pathlib import Path
from typing import Final

import pytest
from sqlalchemy import select, update

from ava.content.tables import users
from ava.notices.assets import NOTICE_VERSION
from bot.asset_lines import EN
from bot.replies import LINES

from ..conftest import Databases
from ..support.ava_client import add_person, admin_headers, headers
from ..support.bot_conversation import talk_to_bot
from ..support.both_chats import BothChats
from ..support.fake_telegram import last_buttons
from ..support.whatsapp_assets import (
    DraftedEntry,
    DraftedHolding,
    drafted_entries,
    drafted_holdings,
    entry_draft_count,
    someone_with_assets,
)
from ..support.whatsapp_fixtures import new_message_id, photo_event, text_event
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
    await chats.answer("aonfor:1:", "ya")
    for user_id in chats.people:
        assert await drafted_holdings(chats.databases, user_id) == [holding]
        assert await entry_draft_count(chats.databases, user_id) == 0


@pytest.mark.parametrize("text", ["tabungan bca 15jt", "tabungan bca 15jt kemarin"])
async def test_spending_drafts_the_message_as_it_was_written(chats: BothChats, text: str) -> None:
    """The same name, amount and day as the entry route reads from the message itself, for
    someone in the same time zone: a draft's day is its person's own, and the two chats'
    people sit in different zones (bug 157)."""
    await chats.say(text)
    await chats.answer_question(is_holding=False)
    for user_id in chats.people:
        direct = await _drafted_directly(chats, text, await _time_zone(chats, user_id))
        assert await drafted_entries(chats.databases, user_id) == [direct]
        assert await drafted_holdings(chats.databases, user_id) == []


async def _time_zone(chats: BothChats, user_id: uuid.UUID) -> str:
    query = select(users.c.time_zone).where(users.c.user_id == user_id)
    async with chats.databases.owner.connect() as connection:
        return str(await connection.scalar(query))


async def _drafted_directly(chats: BothChats, text: str, time_zone: str) -> DraftedEntry:
    user_id = await add_person(chats.databases.app)
    async with chats.databases.owner.begin() as connection:
        is_theirs = users.c.user_id == user_id
        await connection.execute(update(users).where(is_theirs).values(time_zone=time_zone))
    body = {"user_id": str(user_id), "text": text, "channel": "web"}
    drafted = await chats.whatsapp.ava.post("/v1/entries/drafts", json=body, headers=headers())
    assert drafted.status_code == 200, drafted.text
    [entry] = await drafted_entries(chats.databases, user_id)
    return entry


async def test_declining_the_notice_says_nothing_was_saved_and_how_to_record_it(
    chats: BothChats,
) -> None:
    await chats.say("tabungan bca 15jt")
    await chats.answer_question(is_holding=True)
    nothing_saved = EN.nothing_saved.format(spending=EN.spending_button)
    assert await chats.answer("aonfor:0:", "batal") == (nothing_saved, nothing_saved)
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
    monkeypatch.setattr("ava.api.assets.NOTICE_VERSION", NOTICE_VERSION + 1)
    await chats.answer("aonfor:1:", "ya")
    for user_id in chats.people:
        assert await drafted_holdings(chats.databases, user_id) == []
    await chats.answer("aonfor:1:", "ya")
    for user_id in chats.people:
        assert len(await drafted_holdings(chats.databases, user_id)) == 1


async def _pause_both(chats: BothChats) -> None:
    for user_id in chats.people:
        path, body = f"/v1/admin/people/{user_id}/freeze", {"reason": "asked"}
        paused = await chats.whatsapp.ava.post(path, json=body, headers=admin_headers())
        assert paused.status_code == 200, paused.text


async def test_a_paused_person_hears_so_at_once_and_is_asked_nothing(chats: BothChats) -> None:
    await _pause_both(chats)
    before = len(chats.telegram.seen())
    heard = await chats.whatsapp.say(chats.lid, "tabungan bca 15jt")
    await chats.telegram.person.say("tabungan bca 15jt")
    assert chats.telegram.seen()[before:] == heard == [LINES["en"].frozen]


@pytest.mark.parametrize("asked_up_to", ["the question", "the notice"])
async def test_someone_paused_in_the_middle_hears_so_and_nothing_is_drafted(
    chats: BothChats, asked_up_to: str
) -> None:
    await chats.say("tabungan bca 15jt")
    if asked_up_to == "the question":
        await _pause_both(chats)
        await chats.answer_question(is_holding=True)
    else:
        await chats.answer_question(is_holding=True)
        await _pause_both(chats)
        await chats.answer("aonfor:1:", "ya")
    assert LINES["en"].frozen in chats.telegram.seen()[-1]
    assert LINES["en"].frozen in chats.whatsapp.waha.texts[-1]
    for user_id in chats.people:
        assert await drafted_holdings(chats.databases, user_id) == []


async def test_a_card_number_is_refused_at_once(chats: BothChats) -> None:
    refused = LINES["en"].sensitive
    assert await chats.say("tabungan 4111 1111 1111 1111 15jt") == (refused, refused)


async def test_a_later_message_is_asked_about_again_but_a_retried_one_is_not(
    chats: BothChats,
) -> None:
    event = text_event(chats.lid, "tabungan bca 15jt", message_id=new_message_id())
    [asked], again = await chats.whatsapp.send(event), await chats.whatsapp.send(event)
    [spending] = await chats.whatsapp.say(chats.lid, "1")
    [asked_later] = await chats.whatsapp.say(chats.lid, "deposito 50jt")
    assert again == []
    assert EN.spend_or_hold not in spending
    assert asked.startswith(EN.spend_or_hold) and asked_later.startswith(EN.spend_or_hold)


async def test_a_new_message_closes_the_question(chats: BothChats) -> None:
    await chats.say("tabungan bca 15jt")
    await chats.say("kopi 35rb")
    await chats.whatsapp.say(chats.lid, "2")  # answers nothing now
    assert await drafted_holdings(chats.databases, chats.whatsapp_user) == []
    assert await _notice_questions(chats) == 0


async def _notice_questions(chats: BothChats) -> int:
    """How many times WhatsApp showed the notice."""
    return sum(
        "*yes*" in text and "*cancel*" in text and "Switch" in text
        for text in chats.whatsapp.waha.texts
    )


async def test_a_second_tap_on_switch_on_drafts_no_second_holding(chats: BothChats) -> None:
    await chats.say("tabungan bca 15jt")
    await chats.answer_question(is_holding=True)
    switch_on = next(b for b in last_buttons(chats.telegram.session) if b.startswith("aonfor:1:"))
    await chats.telegram.person.tap(switch_on)
    await chats.telegram.person.tap(switch_on)
    assert len(await drafted_holdings(chats.databases, chats.telegram_user)) == 1
