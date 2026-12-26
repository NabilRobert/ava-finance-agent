"""On WhatsApp, a bare amount asks what it was for (D112), with the line Telegram sends;
the name brings back the usual draft, and "batal" ends the wait, not an older draft. Ava
keeps the wait, so it outlasts a restart of the service, and a captioned photo waits with
its amount; a restart loses that photo, and the name is told so instead of saving without it."""

import httpx
import pytest
from sqlalchemy import Table, func, select

from ava.content.tables import attachments, entry_drafts, ledger_entries
from ava_client.whatsapp import WhatsApp
from bot import waiting_photos
from bot.lines_id import ID as BOT_ID
from whatsapp.lines import ID

from ..conftest import Databases
from ..support.ava_client import headers, jpeg
from ..support.whatsapp_fixtures import photo_event, text_event
from ..support.whatsapp_people import connected_person
from ..support.whatsapp_talk import talk


async def _count(databases: Databases, table: Table) -> int:
    async with databases.owner.connect() as connection:
        return await connection.scalar(select(func.count()).select_from(table)) or 0


async def _drafts_kept(databases: Databases) -> int:
    return await _count(databases, entry_drafts)


async def test_a_bare_amount_asks_its_name_in_whatsapp_bold(databases: Databases) -> None:
    _, lid = await connected_person(databases.app)
    async with talk(databases.app) as chat:
        [asked] = await chat.say(lid, "Rp 50rb")
    assert asked == (
        "Rp 50rb untuk apa? Balas namanya, misalnya *kopi*. Lain kali bisa langsung: *kopi Rp 50rb*"
    )


async def test_the_name_brings_back_the_usual_draft_to_save(databases: Databases) -> None:
    _, lid = await connected_person(databases.app)
    async with talk(databases.app) as chat:
        await chat.say(lid, "25rb")
        [card] = await chat.say(lid, "kopi")
        await chat.say(lid, "ya")
    assert "kopi" in card and "*ya*" in card
    assert await _drafts_kept(databases) == 0  # saved


async def test_batal_ends_the_wait_and_leaves_the_older_draft_alone(
    databases: Databases,
) -> None:
    _, lid = await connected_person(databases.app)
    async with talk(databases.app) as chat:
        await chat.say(lid, "teh 10rb")
        await chat.say(lid, "25rb")
        [cancelled] = await chat.say(lid, "batal")
        [nothing_open] = await chat.say(lid, "ya")
    assert cancelled == BOT_ID.name_wait_cancelled
    assert nothing_open == ID.nothing_open  # "ya" can't save the older draft
    assert await _drafts_kept(databases) == 1  # the older draft, forgotten by the chat


async def test_a_photo_captioned_with_only_an_amount_is_asked_its_name_and_kept(
    databases: Databases,
) -> None:
    _, lid = await connected_person(databases.app)
    async with talk(databases.app) as chat:
        chat.waha.photo = jpeg(400, 300)
        [asked] = await chat.send(photo_event(lid, "25rb", "image/jpeg"))
        await chat.say(lid, "kopi")
        await chat.say(lid, "ya")
    assert asked.startswith("25rb untuk apa?")
    assert await _count(databases, attachments) == 1


async def test_a_photo_that_names_the_wait_leaves_no_question_open(databases: Databases) -> None:
    _, lid = await connected_person(databases.app)
    async with talk(databases.app) as chat:
        await chat.say(lid, "25rb")
        await chat.send(photo_event(lid, "kopi", "image/jpeg"))
        await chat.say(lid, "batal")
        [nothing_open] = await chat.say(lid, "ya")
    assert nothing_open == ID.nothing_open  # the named card went with "batal"
    assert await _count(databases, ledger_entries) == 0


async def test_batal_after_a_restart_still_ends_the_wait(databases: Databases) -> None:
    _, lid = await connected_person(databases.app)
    async with talk(databases.app) as chat:
        await chat.say(lid, "25rb")
    async with talk(databases.app) as restarted:  # a new service: nothing in memory
        [cancelled] = await restarted.say(lid, "batal")
    assert cancelled == BOT_ID.name_wait_cancelled
    assert await _drafts_kept(databases) == 0


async def test_a_name_after_a_restart_says_the_waiting_photo_was_lost(
    databases: Databases,
) -> None:
    _, lid = await connected_person(databases.app)
    async with talk(databases.app) as chat:
        chat.waha.photo = jpeg(400, 300)
        await chat.send(photo_event(lid, "25rb", "image/jpeg"))
    async with talk(databases.app) as restarted:  # a new service: the photo is gone
        named = await restarted.say(lid, "kopi")
    assert named == [ID.photo_lost]


async def test_ya_after_a_lost_photo_saves_nothing(databases: Databases) -> None:
    _, lid = await connected_person(databases.app)
    async with talk(databases.app) as chat:
        chat.waha.photo = jpeg(400, 300)
        await chat.send(photo_event(lid, "25rb", "image/jpeg"))
    async with talk(databases.app) as restarted:
        restarted.waha.photo = jpeg(400, 300)
        await restarted.say(lid, "kopi")
        [nothing_open] = await restarted.say(lid, "ya")
    assert nothing_open == ID.nothing_open
    assert await _count(databases, ledger_entries) == 0
    assert await _count(databases, attachments) == 0
    assert await _drafts_kept(databases) == 0  # the named draft went in Ava too


async def test_a_name_sent_again_keeps_the_photo_its_card_took(
    databases: Databases, monkeypatch: pytest.MonkeyPatch
) -> None:
    """WAHA sends a message again when its handling failed after the card was made: the
    card already holds the photo, so the repeat is no lost photo and drops nothing."""
    _, lid = await connected_person(databases.app)
    named = text_event(lid, "kopi")
    real = WhatsApp.first_summary
    calls: list[str] = []

    async def failing_for_the_name(self: WhatsApp, user_id: str) -> object:
        calls.append(user_id)
        if len(calls) == 2:  # the name's first handling, after its card was made
            raise httpx.ConnectError("Ava blipped")
        return await real(self, user_id)

    monkeypatch.setattr(WhatsApp, "first_summary", failing_for_the_name)
    async with talk(databases.app) as chat:
        chat.waha.photo = jpeg(400, 300)
        await chat.send(photo_event(lid, "25rb", "image/jpeg"))
        assert (await chat.post(named)).status_code == 500
        [card] = await chat.send(named)
        await chat.say(lid, "ya")
    assert "kopi" in card
    assert await _count(databases, ledger_entries) == 1
    assert await _count(databases, attachments) == 1


async def test_ubah_after_a_lost_photo_says_nothing_is_open(
    databases: Databases, monkeypatch: pytest.MonkeyPatch
) -> None:
    _, lid = await connected_person(databases.app)
    async with talk(databases.app) as chat:
        chat.waha.photo = jpeg(400, 300)
        await chat.send(photo_event(lid, "25rb", "image/jpeg"))
        # Lost without a restart: the kept photo's time ran out on this service's clock.
        monkeypatch.setattr(waiting_photos, "NAME_WAIT_SECONDS", 0)
        assert await chat.say(lid, "kopi") == [ID.photo_lost]
        assert await chat.say(lid, "ubah") == [ID.nothing_open]


async def test_a_text_only_amount_named_after_a_restart_gets_its_card(
    databases: Databases,
) -> None:
    _, lid = await connected_person(databases.app)
    async with talk(databases.app) as chat:
        await chat.say(lid, "25rb")
    async with talk(databases.app) as restarted:
        [card] = await restarted.say(lid, "kopi")
    assert "kopi" in card and "*ya*" in card


async def test_a_typed_bold_mark_does_not_break_the_question_s_bold(
    databases: Databases,
) -> None:
    _, lid = await connected_person(databases.app)
    async with talk(databases.app) as chat:
        [asked] = await chat.say(lid, "*25rb*")
    assert asked.startswith("25rb untuk apa?")
    assert asked.endswith("*kopi 25rb*")


async def test_a_waiting_photo_never_goes_to_an_amount_that_replaced_its_wait(
    databases: Databases,
) -> None:
    user_id, lid = await connected_person(databases.app)
    async with talk(databases.app) as chat:
        chat.waha.photo = jpeg(400, 300)
        await chat.send(photo_event(lid, "25rb", "image/jpeg"))
        await chat.ava.post(  # a new wait on the web replaces the photo's
            "/v1/entries/drafts",
            json={"user_id": str(user_id), "text": "50rb"},
            headers={**headers(), "X-Ava-Channel": "web"},
        )
        await chat.say(lid, "bensin")
        await chat.say(lid, "ya")
    assert await _count(databases, ledger_entries) == 1  # bensin 50rb, saved
    assert await _count(databases, attachments) == 0  # without the 25rb's receipt


@pytest.mark.parametrize("typed", ["_25rb_", "~25rb~", "```25rb```"])
async def test_no_typed_formatting_mark_breaks_the_question_s_bold(
    databases: Databases, typed: str
) -> None:
    _, lid = await connected_person(databases.app)
    async with talk(databases.app) as chat:
        [asked] = await chat.say(lid, typed)
    assert asked.startswith("25rb untuk apa?")
    assert asked.endswith("*kopi 25rb*")
