"""The first setup's unhappy paths (D43 on WhatsApp): a number in the wrong place, a pause, a
restart, two quick answers, someone blocked or deleting, and Ava refusing the answers. None
leaves a person stuck in the setup."""

import asyncio
import json
import uuid
from datetime import UTC, datetime
from typing import Final

import httpx
import pytest
from sqlalchemy import Row, select

from ava.content.tables import users
from ava.metadata.vocabulary import ApprovalStatus
from ava_client import AvaClient
from whatsapp.chat_state import SETUP_QUESTION_SECONDS, ChatState, SetupQuestion
from whatsapp.context import ChatContext
from whatsapp.first_setup import read_message, reply_in_setup, setup_body, start_setup
from whatsapp.gateway import IncomingMessage
from whatsapp.help_lines import ID as HELP_ID
from whatsapp.lines import EN as OWN_EN
from whatsapp.setup_lines import ID
from whatsapp.sign_up_lines import ID as SIGN_UP_ID

from ..conftest import Databases
from ..support.whatsapp_fixtures import WEB_URL, FakeWaha, gateway_for, new_lid
from ..support.whatsapp_people import (
    before_the_username_question,
    connected_person,
    set_status,
)
from ..support.whatsapp_talk import Talk, talk


async def _joined(chat: Talk, lid: str) -> str:
    """A stranger shown the agreement who accepted it: their user id."""
    await chat.say(lid, "halo")
    await chat.say(lid, "setuju")
    return chat.newcomers.told[-1]


async def _person(databases: Databases, user_id: str) -> Row[*tuple[object, ...]]:
    async with databases.owner.connect() as connection:
        query = select(users).where(users.c.user_id == uuid.UUID(user_id))
        return (await connection.execute(query)).one()


def _message(text: str | None, has_media: bool = False) -> IncomingMessage:
    return IncomingMessage("message-1", "chat@lid", text, datetime.now(UTC), has_media)


# The language question's labels, as first_setup lists them.
LANGUAGE_LABELS: Final = ("English", "Bahasa Indonesia", "\u65e5\u672c\u8a9e")


class Clock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


async def test_a_number_after_the_setup_is_finished_is_no_answer(databases: Databases) -> None:
    lid = new_lid()
    async with talk(databases.app) as chat:
        user_id = await _joined(chat, lid)
        for answer in ("2", "1", "1"):  # Bahasa Indonesia, Rupiah, WIB
            await chat.say(lid, answer)
        heard = await chat.say(lid, "3")
    assert not any(text.startswith(ID.off_list.split("{")[0]) for text in heard)
    person = await _person(databases, user_id)
    assert (person.language, person.home_currency, person.time_zone) == (
        "id",
        "IDR",
        "Asia/Jakarta",
    )  # unchanged by the "3"


@pytest.mark.parametrize("answers", [(), ("2",), ("2", "1")])  # at each of the three questions
async def test_batal_leaves_the_setup_as_nanti_does_at_every_question(
    databases: Databases, answers: tuple[str, ...]
) -> None:
    """Bug 133: "batal" answered "no draft waiting", and the next number still answered."""
    lid = new_lid()
    async with talk(databases.app) as chat:
        await _joined(chat, lid)
        for answer in answers:
            await chat.say(lid, answer)
        closing = await chat.say(lid, "batal")
        after = await chat.say(lid, "1")
    assert closing[0].startswith(ID.skipped)
    hint = ID.reply_hint.format(later="nanti")
    assert not any(hint in text for text in after)  # no setup question is open any more


async def test_nanti_with_no_setup_open_gets_the_help(databases: Databases) -> None:
    _, lid = await connected_person(databases.app)
    async with talk(databases.app) as chat:
        [heard] = await chat.say(lid, "nanti")
    assert heard.startswith(HELP_ID.heading)


async def test_a_setup_question_closes_after_ten_minutes() -> None:
    clock = Clock()
    state = ChatState(clock=clock)
    state.ask_setup("person", SetupQuestion(clock(), "id"))
    clock.now += SETUP_QUESTION_SECONDS - 1
    assert state.setup_of("person") is not None
    clock.now += 1
    assert state.setup_of("person") is None
    assert state.setting_up == {}  # forgotten, not kept until a restart


async def test_after_a_restart_the_person_goes_on_with_the_defaults(databases: Databases) -> None:
    lid = new_lid()
    async with talk(databases.app) as chat:
        user_id = await _joined(chat, lid)
    async with talk(databases.app) as restarted:
        [card] = await restarted.say(lid, "kopi 35rb")
    assert "Rp35.000" in card
    # Nothing was answered, so Telegram or the web may still offer the setup.
    assert (await _person(databases, user_id)).setup_done_at is None


async def test_after_a_restart_the_language_already_chosen_is_kept(databases: Databases) -> None:
    lid = new_lid()
    async with talk(databases.app) as chat:
        user_id = await _joined(chat, lid)
        await chat.say(lid, "1")  # English; the currency question is open
    async with talk(databases.app) as restarted:
        # The restart closed the setup, so the username question follows the entry.
        [card] = before_the_username_question(await restarted.say(lid, "kopi 35rb"), "en")
    assert card.endswith(OWN_EN.draft_words.format(yes="yes", edit="edit", cancel="cancel"))
    person = await _person(databases, user_id)
    assert (person.language, person.home_currency) == ("en", "IDR")


async def test_after_a_restart_the_zone_of_the_currency_chosen_is_kept(
    databases: Databases,
) -> None:
    lid = new_lid()
    async with talk(databases.app) as chat:
        user_id = await _joined(chat, lid)
        await chat.say(lid, "2")
        await chat.say(lid, "2")  # Yen; the zone question is open
    async with talk(databases.app) as restarted:
        await restarted.say(lid, "kopi 500")
    person = await _person(databases, user_id)
    assert (person.home_currency, person.time_zone) == ("JPY", "Asia/Tokyo")


async def test_three_quick_answers_are_each_read_once() -> None:
    """Three messages handled at once: each moves the setup on before it waits for Ava,
    so the second answers the currency and the third the zone, not the language again.
    (The in-process harness answers one message at a time, so this drives the setup
    directly.)"""
    saved: list[object] = []

    async def slow_ava(request: httpx.Request) -> httpx.Response:
        await asyncio.sleep(0.01)  # Ava is slow: the other message runs meanwhile
        saved.append(json.loads(request.content))
        return httpx.Response(200, json={"status": "set_up"})

    transport = httpx.MockTransport(slow_ava)
    async with httpx.AsyncClient(transport=transport, base_url="http://ava") as http:
        context = ChatContext(AvaClient(http, "key", "whatsapp"), gateway_for(FakeWaha()), WEB_URL)
        start_setup(context, "person", "id")
        heard = await asyncio.gather(
            reply_in_setup(context, "person", _message("2"), None),
            reply_in_setup(context, "person", _message("2"), None),
            reply_in_setup(context, "person", _message("2"), None),
        )
    first, second, third = (replies[0] for replies in heard if replies is not None)
    assert first.startswith(ID.currency_question)
    assert second.startswith(ID.zone_question.format(default="JST"))
    done = ID.done.format(language="Bahasa Indonesia", currency="Yen (¥)", zone="WITA")
    assert third.startswith(done)
    assert saved == [
        {"language": "id"},
        {"language": "id", "home_currency": "JPY", "time_zone": "JST"},
        {"language": "id", "home_currency": "JPY", "time_zone": "WITA"},
    ]


async def test_someone_blocked_mid_setup_hears_nothing(databases: Databases) -> None:
    lid = new_lid()
    async with talk(databases.app) as chat:
        user_id = await _joined(chat, lid)
        await set_status(databases.app, uuid.UUID(user_id), ApprovalStatus.DECLINED)
        heard = [await chat.say(lid, text) for text in ("1", "nanti")]
    assert heard == [[], []]
    assert (await _person(databases, user_id)).setup_done_at is None


async def test_someone_deleting_mid_setup_is_told_how_to_undo_then_resumes(
    databases: Databases,
) -> None:
    lid = new_lid()
    async with talk(databases.app) as chat:
        await _joined(chat, lid)
        await chat.say(lid, "hapus data")
        await chat.say(lid, "ya")
        waiting = await chat.say(lid, "1")
        await chat.say(lid, "urungkan")
        [asked] = await chat.say(lid, "2")
    assert waiting == [SIGN_UP_ID.deleting_waits.format(undo="urungkan")]
    assert asked.startswith(ID.currency_question)  # the setup was still open


async def test_answers_ava_refuses_keep_the_defaults_and_close_the_setup(
    databases: Databases, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def refuse(_client: AvaClient, user_id: str, _choices: object) -> None:
        request = httpx.Request("PUT", f"http://ava/v1/people/{user_id}/setup")
        raise httpx.HTTPStatusError("refused", request=request, response=httpx.Response(404))

    lid = new_lid()
    async with talk(databases.app) as chat:
        await _joined(chat, lid)
        monkeypatch.setattr(AvaClient, "save_setup", refuse)
        [closing] = await chat.say(lid, "1")
        heard = await chat.say(lid, "nanti")
    assert closing.startswith(f"{ID.skipped}\n\n")  # in the language it had: nothing kept
    assert heard[0].startswith(HELP_ID.heading)  # no setup open any more


def test_a_photo_a_large_number_or_text_with_a_digit_is_an_entry() -> None:
    for message in (_message("", has_media=True), _message("35000"), _message("kopi 35rb")):
        assert read_message(message, LANGUAGE_LABELS).kind == "entry"


def test_a_number_too_long_for_int_is_an_entry_not_a_crash() -> None:
    assert read_message(_message("9" * 4400), LANGUAGE_LABELS).kind == "entry"


def test_a_full_width_number_is_read_as_an_answer() -> None:
    full_width_two = "\uff12"  # what a Japanese keyboard types for 2
    reading = read_message(_message(full_width_two), LANGUAGE_LABELS)
    assert (reading.kind, reading.number) == ("answer", 2)


def test_a_sticker_or_a_word_is_not_an_answer() -> None:
    for message in (_message(None), _message("inggris"), _message("²")):
        assert read_message(message, LANGUAGE_LABELS).kind == "not_an_answer"


@pytest.mark.parametrize(
    "text",
    ["2. Bahasa Indonesia", "2) bahasa indonesia", "2: BAHASA INDONESIA", "Bahasa Indonesia"],
)
def test_a_list_line_or_a_label_typed_back_is_read_as_that_answer(text: str) -> None:
    reading = read_message(_message(text), LANGUAGE_LABELS)
    assert (reading.kind, reading.number) == ("answer", 2)


def test_a_label_without_its_bracket_is_read_as_that_answer() -> None:
    reading = read_message(_message("rupiah"), ("Rupiah (Rp)", "Yen (\u00a5)"))
    assert (reading.kind, reading.number) == ("answer", 1)


def test_a_label_under_another_ones_number_is_asked_again_not_recorded() -> None:
    assert read_message(_message("1. Bahasa Indonesia"), LANGUAGE_LABELS).kind == "not_an_answer"


def test_the_setup_body_sends_the_zone_of_the_currency_until_one_is_chosen() -> None:
    assert setup_body(()) == {}
    assert setup_body(("ja",)) == {"language": "ja"}
    assert setup_body(("ja", "JPY")) == {
        "language": "ja",
        "home_currency": "JPY",
        "time_zone": "JST",
    }
    assert setup_body(("id", "IDR")) == {
        "language": "id",
        "home_currency": "IDR",
        "time_zone": "WIB",
    }
    assert setup_body(("ja", "JPY", "WIB"))["time_zone"] == "WIB"  # a choice beats the default
    assert "summary_at" not in setup_body(("ja", "JPY", "WIB"))  # the summary keeps its default


def test_an_empty_message_is_not_read_as_a_label() -> None:
    zone_labels = ("WIB (Jakarta)", "WITA (Makassar)", "WIT (Jayapura)", "JST (Tokyo)")
    assert read_message(_message(None), zone_labels).kind == "not_an_answer"
