"""A new draft that takes the place of an unsaved one says so (D116): one line, in the same
message as the new card, naming the older draft, and never for the same draft shown again
or for one already saved or dropped. All data made up."""

from collections.abc import Iterator
from dataclasses import dataclass, field
from typing import cast

import httpx
import pytest
from sqlalchemy import update

from ava.content.tables import users
from ava_client.whatsapp import WhatsApp
from whatsapp.chat_state import ChatState, OpenDraft
from whatsapp.context import ChatContext, voice_for
from whatsapp.drafts import shown_draft
from whatsapp.lines import ID
from whatsapp.name_wait import Sent

from ..conftest import Databases
from ..support.whatsapp_fixtures import new_message_id, photo_event, text_event
from ..support.whatsapp_people import connected_person
from ..support.whatsapp_talk import talk


def _replaced(draft: str) -> str:
    return ID.draft_replaced.format(draft=draft)


def _replaced_with_photo(draft: str) -> str:
    return ID.draft_replaced_with_photo.format(draft=draft)


def _is_noted(text: str) -> bool:
    """Whether a reply carries either replaced-draft line."""
    before, _, _ = ID.draft_replaced.partition("{draft}")
    return text.startswith(before)


async def test_a_second_entry_names_the_unsaved_first_in_its_cards_message(
    databases: Databases,
) -> None:
    _, lid = await connected_person(databases.app)
    async with talk(databases.app) as chat:
        await chat.say(lid, "kopi 35rb")
        [card] = await chat.say(lid, "nasi goreng 20rb")
    assert card.startswith(_replaced("kopi · Rp35.000") + "\n\n")
    assert "nasi goreng" in card and "*ya*" in card


async def test_a_third_entry_names_only_the_draft_it_replaced(databases: Databases) -> None:
    _, lid = await connected_person(databases.app)
    async with talk(databases.app) as chat:
        await chat.say(lid, "kopi 35rb")
        await chat.say(lid, "nasi 20rb")
        [card] = await chat.say(lid, "parkir 5rb")
    assert card.startswith(_replaced("nasi · Rp20.000"))
    assert "kopi" not in card


@pytest.mark.parametrize("word", ["ya", "batal"])
async def test_an_entry_after_the_draft_was_saved_or_dropped_names_nothing(
    databases: Databases, word: str
) -> None:
    _, lid = await connected_person(databases.app)
    async with talk(databases.app) as chat:
        await chat.say(lid, "kopi 35rb")
        await chat.say(lid, word)
        [card] = await chat.say(lid, "nasi 20rb")
    assert not _is_noted(card)


async def test_an_entry_during_an_open_edit_changes_the_same_draft_and_names_nothing(
    databases: Databases,
) -> None:
    _, lid = await connected_person(databases.app)
    async with talk(databases.app) as chat:
        await chat.say(lid, "kopi 35rb")
        await chat.say(lid, "ubah")
        heard = await chat.say(lid, "kopi latte 40rb")
    assert heard and not any(_is_noted(text) for text in heard)


async def test_a_photo_entry_replacing_a_text_one_names_it(databases: Databases) -> None:
    _, lid = await connected_person(databases.app)
    async with talk(databases.app) as chat:
        await chat.say(lid, "kopi 35rb")
        [card] = await chat.send(photo_event(lid, "struk indomaret 85rb", "image/jpeg"))
    assert card.startswith(_replaced("kopi · Rp35.000"))


async def test_a_text_entry_replacing_a_photo_one_asks_for_the_photo_again(
    databases: Databases,
) -> None:
    _, lid = await connected_person(databases.app)
    async with talk(databases.app) as chat:
        await chat.send(photo_event(lid, "struk indomaret 85rb", "image/jpeg"))
        [card] = await chat.say(lid, "kopi 35rb")
    assert card.startswith(_replaced_with_photo("struk indomaret · Rp85.000"))


async def test_a_draft_still_choosing_its_amount_is_named_without_one(
    databases: Databases,
) -> None:
    _, lid = await connected_person(databases.app)
    async with talk(databases.app) as chat:
        await chat.say(lid, "kopi 25")  # rupiah or thousands: Yosan lists the choices
        [card] = await chat.say(lid, "nasi 20rb")
    assert card.startswith(_replaced("kopi") + "\n\n")


async def test_a_draft_choosing_its_amount_after_an_edit_is_named_as_edited(
    databases: Databases,
) -> None:
    _, lid = await connected_person(databases.app)
    async with talk(databases.app) as chat:
        await chat.say(lid, "kopi 35rb")
        await chat.say(lid, "ubah")
        await chat.say(lid, "roti 25 makan")  # renamed, and its amount is unclear
        [card] = await chat.say(lid, "nasi 20rb")
    assert card.startswith(_replaced("roti") + "\n\n")


class NoAva:
    """Ava isn't asked: the answer is already in hand."""


@dataclass
class StateOnly:
    state: ChatState = field(default_factory=ChatState)
    client: NoAva = field(default_factory=NoAva)


async def test_a_cancelled_name_wait_never_names_the_open_card() -> None:
    """Only a new name question takes the open card; any other answer about a wait leaves
    the card open, so naming it as unsaved would be false."""
    held = StateOnly()
    held.state.keep_draft("person", OpenDraft("draft-1", "kopi", name="kopi", amount_minor=35000))
    context = cast(ChatContext, held)
    voice = voice_for("id")
    heard = shown_draft(context, "person", {"status": "name_cancelled"}, voice, Sent())
    assert heard == [voice.bot.name_wait_cancelled]


async def test_picking_the_amount_shows_the_same_draft_and_names_nothing(
    databases: Databases,
) -> None:
    _, lid = await connected_person(databases.app)
    async with talk(databases.app) as chat:
        await chat.say(lid, "kopi 25")
        [picked] = await chat.say(lid, "2")
    assert "*ya*" in picked and not _is_noted(picked)


async def test_a_bare_amount_names_the_card_it_replaced_and_its_naming_does_not(
    databases: Databases,
) -> None:
    _, lid = await connected_person(databases.app)
    async with talk(databases.app) as chat:
        await chat.say(lid, "kopi 35rb")
        [asked] = await chat.say(lid, "30000")
        [named] = await chat.say(lid, "parkir")
    assert asked.startswith(_replaced("kopi · Rp35.000"))
    assert "parkir" in named and not _is_noted(named)


async def test_a_long_name_is_cut_short_in_the_line(databases: Databases) -> None:
    _, lid = await connected_person(databases.app)
    long_name = "makan siang bersama teman kantor di warung padang dekat stasiun"
    async with talk(databases.app) as chat:
        await chat.say(lid, f"{long_name} 85rb")
        [card] = await chat.say(lid, "kopi 35rb")
    line = card.split("\n\n")[0]
    assert "…" in line and long_name not in line and "Rp85.000" in line


async def test_a_yen_draft_is_named_in_yen(databases: Databases) -> None:
    user_id, lid = await connected_person(databases.app)
    async with databases.app.begin() as connection:
        await connection.execute(
            update(users).where(users.c.user_id == user_id).values(home_currency="JPY")
        )
    async with talk(databases.app) as chat:
        await chat.say(lid, "ramen 1200")
        [card] = await chat.say(lid, "kopi 500")
    assert card.startswith(_replaced("ramen · ¥1,200"))


@pytest.fixture
def summary_fails_once(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """Something after the card fails once, so the webhook answers 500 and WAHA retries."""
    real = WhatsApp.first_summary
    failures = [httpx.ConnectError("Ava blipped")]

    async def failing_once(self: WhatsApp, user_id: str) -> object:
        if failures:
            raise failures.pop()
        return await real(self, user_id)

    monkeypatch.setattr(WhatsApp, "first_summary", failing_once)
    yield


@pytest.mark.usefixtures("summary_fails_once")
async def test_a_retried_message_shows_its_own_draft_again_and_names_nothing(
    databases: Databases,
) -> None:
    _, lid = await connected_person(databases.app)
    event = text_event(lid, "kopi 35rb", message_id=new_message_id())
    async with talk(databases.app) as chat:
        first = await chat.post(event)
        heard = await chat.send(event)
    assert first.status_code == 500
    assert heard and not any(_is_noted(text) for text in heard)


async def test_a_names_formatting_marks_are_left_out_of_the_line(databases: Databases) -> None:
    _, lid = await connected_person(databases.app)
    async with talk(databases.app) as chat:
        await chat.say(lid, "_kopi_ ~susu~ 35rb")
        [card] = await chat.say(lid, "nasi 20rb")
    line = card.split("\n\n")[0]
    assert "kopi susu · Rp35.000" in line and not any(mark in line for mark in "_~*")
