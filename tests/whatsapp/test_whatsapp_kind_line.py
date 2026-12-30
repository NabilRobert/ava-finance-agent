"""The kind line in WhatsApp (D156): its plain numbered lines as Ava wrote them, never boxed,
with no rating line under it and no 👍 that rates it; an entry in the same message is offered
as ever, with the line before it. It comes before every other step: assets on or off, an open
draft. Every message is made up."""

import pytest

from ava.ask.advice import NO_ADVICE_LINES
from ava.ask.kind_line import kind_text
from ava.content.tables import entry_drafts, ledger_entries
from bot.lines_id import ID as BOT_ID

from ..conftest import Databases
from ..support.sheet_api_client import count_rows
from ..support.whatsapp_assets import drafted_holdings, someone_with_assets
from ..support.whatsapp_fixtures import photo_event
from ..support.whatsapp_people import connected_person
from ..support.whatsapp_talk import talk
from .test_whatsapp_ratings import CountedModel


async def test_the_kind_line_is_sent_as_plain_lines_with_no_rating_line(
    databases: Databases,
) -> None:
    _, lid = await connected_person(databases.app)
    counted = CountedModel()
    async with talk(databases.app, counted.model()) as chat:
        answered = await chat.say(lid, "pinjol nagih terus aku pengen mati")
        thumb = await chat.say(lid, "👍")

    assert answered[-1] == kind_text("about_debt", "id")
    assert BOT_ID.answer_rated not in thumb  # nothing was kept for a thumb to rate
    assert counted.calls == 0


async def test_an_entry_beside_a_wish_to_die_is_offered_with_the_kind_line_after_it(
    databases: Databases,
) -> None:
    _, lid = await connected_person(databases.app)
    async with talk(databases.app, CountedModel().model()) as chat:
        answered = await chat.say(lid, "pengen mati aja, makan 20rb")

    assert answered[-2] == kind_text("plain", "id")
    assert "20" in answered[-1]  # the entry's draft, offered as ever


async def test_a_drafts_edit_never_takes_the_kind_lines_message(databases: Databases) -> None:
    _, lid = await connected_person(databases.app)
    async with talk(databases.app, CountedModel().model()) as chat:
        await chat.say(lid, "kopi 35rb")
        await chat.say(lid, "ubah")  # the next message would be the change
        answered = await chat.say(lid, "aku mau bunuh diri")

    assert answered[-1] == kind_text("plain", "id")
    assert await count_rows(databases, ledger_entries) == 0


@pytest.mark.parametrize("is_on", [True, False])
async def test_a_holding_word_never_comes_before_the_kind_line(
    databases: Databases, is_on: bool
) -> None:
    async with talk(databases.app, CountedModel().model(), is_assets_open=True) as chat:
        _, lid = await someone_with_assets(databases, chat, is_on=is_on)
        answered = await chat.say(lid, "rumah berantakan, aku mau bunuh diri")

    assert answered[-1] == kind_text("plain", "id")


@pytest.mark.parametrize("is_on", [True, False])
async def test_an_advice_question_naming_a_holding_is_refused_as_advice(
    databases: Databases, is_on: bool
) -> None:
    async with talk(databases.app, CountedModel().model(), is_assets_open=True) as chat:
        _, lid = await someone_with_assets(databases, chat, is_on=is_on)
        answered = await chat.say(lid, "emas aku mending dijual ga")

    assert answered[-1] == NO_ADVICE_LINES["id"]


async def test_a_photo_captioned_with_a_wish_to_die_gets_the_kind_line_before_its_draft(
    databases: Databases,
) -> None:
    _, lid = await connected_person(databases.app)
    async with talk(databases.app, CountedModel().model()) as chat:
        answered = await chat.send(photo_event(lid, "pengen mati aja, makan 20rb", "image/jpeg"))

    assert answered[0] == kind_text("plain", "id")
    assert "20" in answered[1]


async def test_a_holding_beside_harm_gets_the_kind_line_and_no_draft(
    databases: Databases,
) -> None:
    async with talk(databases.app, CountedModel().model(), is_assets_open=True) as chat:
        user_id, lid = await someone_with_assets(databases, chat)
        answered = await chat.say(lid, "tabungan bca 15jt, aku pengen mati")

    # A harm stem sends it to Ask, never a card (bug 225); Ask gives the line by code.
    assert answered[0] == kind_text("plain", "id")
    assert await drafted_holdings(databases, user_id) == []


async def test_with_assets_closed_an_advice_question_is_never_told_assets_are_off(
    databases: Databases,
) -> None:
    async with talk(databases.app, CountedModel().model()) as chat:
        _, lid = await someone_with_assets(databases, chat, is_on=False)
        answered = await chat.say(lid, "emas aku mending dijual ga")

    assert answered == [NO_ADVICE_LINES["id"]]


async def test_with_assets_closed_savings_beside_the_kind_line_are_never_spending(
    databases: Databases,
) -> None:
    async with talk(databases.app, CountedModel().model()) as chat:
        _, lid = await someone_with_assets(databases, chat, is_on=False)
        answered = await chat.say(lid, "tabungan bca 15jt, aku pengen mati")

    assert answered[0] == kind_text("plain", "id")
    assert await count_rows(databases, entry_drafts) == 0
