"""A stranger's first WhatsApp message gets the newcomer guide (newcomer_guide.py): what
Yosan is, that an entry sent before signing up wasn't saved, the two ways in, and the
agreement's summary, all in one message (D70). The next messages soon after get a short
reminder, and "setuju" still accepts the summary shown first. A mistyped code is a connect
attempt, told a code's length, never an entry "not saved" (bug hunt 112, bug 132)."""

from datetime import UTC, datetime

import pytest
from sqlalchemy import func, select

from ava.agreement import CURRENT_VERSION
from ava.content.tables import users
from bot.language import Language
from whatsapp.chat_state import AgreementShown, ChatState
from whatsapp.gateway import IncomingMessage
from whatsapp.lines import LINES, WEB_CONNECT_PATH
from whatsapp.newcomer_guide import GUIDE_REMINDER_SECONDS, is_reminder_due, looks_like_an_entry
from whatsapp.newcomer_lines import EN as NEWCOMER_EN
from whatsapp.newcomer_lines import ID as NEWCOMER_ID
from whatsapp.newcomer_lines import NEWCOMER_LINES
from whatsapp.words import Word, read_word

from ..conftest import Databases
from ..support.whatsapp_fixtures import new_lid, photo_event
from ..support.whatsapp_people import connect_directly, ready_person
from ..support.whatsapp_talk import is_agreement, talk

REMINDER = NEWCOMER_ID.reminder.format(agree="setuju", connect="HUBUNGKAN")
CHAT = "stranger@lid"


async def _people(databases: Databases) -> int:
    async with databases.owner.connect() as connection:
        return int(await connection.scalar(select(func.count()).select_from(users)) or 0)


async def test_an_expense_from_a_stranger_says_it_was_not_saved(databases: Databases) -> None:
    async with talk(databases.app) as chat:
        heard = await chat.say(new_lid(), "kopi 35rb")
    assert is_agreement(heard)
    assert heard[0].startswith(f"{NEWCOMER_ID.intro}\n{NEWCOMER_ID.not_saved}\n\n")
    assert await _people(databases) == 0  # nothing kept before "setuju"


async def test_a_greeting_from_a_stranger_gets_the_guide_without_not_saved(
    databases: Databases,
) -> None:
    async with talk(databases.app) as chat:
        heard = await chat.say(new_lid(), "halo")
    assert is_agreement(heard)
    assert heard[0].startswith(f"{NEWCOMER_ID.intro}\n\n")
    assert NEWCOMER_ID.not_saved not in heard[0]


async def test_the_first_reply_names_both_ways_in_and_ends_with_setuju(
    databases: Databases,
) -> None:
    async with talk(databases.app) as chat:
        [guide] = await chat.say(new_lid(), "halo")
    assert NEWCOMER_ID.ways.format(agree="setuju", connect="HUBUNGKAN") in guide
    assert guide.endswith(NEWCOMER_ID.start.format(agree="setuju"))


async def test_a_receipt_photo_from_a_stranger_says_it_was_not_saved(
    databases: Databases,
) -> None:
    async with talk(databases.app) as chat:
        heard = await chat.send(photo_event(new_lid()))
    assert is_agreement(heard)
    assert NEWCOMER_ID.not_saved in heard[0]


async def test_a_word_typed_in_english_gets_the_guide_in_english(databases: Databases) -> None:
    async with talk(databases.app) as chat:
        heard = await chat.say(new_lid(), "help")
    assert is_agreement(heard, "en")
    assert heard[0].startswith(NEWCOMER_EN.intro)


@pytest.mark.parametrize("text", ["kopi 35rb", "makan siang 50000", "gaji 5jt", "123"])
def test_money_in_a_message_looks_like_an_entry(text: str) -> None:
    message = IncomingMessage("message-1", CHAT, text, datetime.now(UTC))
    assert looks_like_an_entry(message)


@pytest.mark.parametrize("text", ["halo", "ya", "apa itu yosan?", "halo saya 2 orang", None])
def test_a_greeting_or_question_does_not_look_like_an_entry(text: str | None) -> None:
    message = IncomingMessage("message-1", CHAT, text, datetime.now(UTC))
    assert not looks_like_an_entry(message)


async def test_a_strangers_mistyped_code_is_told_a_codes_length(databases: Databases) -> None:
    async with talk(databases.app) as chat:
        heard = await chat.say(new_lid(), "HUBUNGKAN 12345")
    assert heard == [LINES["id"].connect_code_digits]


@pytest.mark.parametrize(
    ("text", "code"),
    [("HUBUNGKAN 12345", "12345"), ("connect 1234567", "1234567"), ("接続 12 34", "1234")],
)
def test_the_connect_word_and_any_digits_read_as_a_connect_attempt(text: str, code: str) -> None:
    typed = read_word(text)
    assert typed is not None
    assert (typed.word, typed.code) == (Word.CONNECT, code)


@pytest.mark.parametrize("language", ["id", "en", "ja"])
def test_a_wrong_code_and_the_guide_name_the_webs_connect_page_alike(language: Language) -> None:
    path = WEB_CONNECT_PATH[language]
    assert path in LINES[language].connect_unknown
    assert path in LINES[language].connect_code_digits
    assert path in NEWCOMER_LINES[language].ways


async def test_the_next_message_soon_after_gets_a_short_reminder(databases: Databases) -> None:
    lid = new_lid()
    async with talk(databases.app) as chat:
        await chat.say(lid, "halo")
        heard = await chat.say(lid, "halo")
    assert heard == [REMINDER]


async def test_an_expense_after_the_guide_gets_the_reminder_with_not_saved(
    databases: Databases,
) -> None:
    lid = new_lid()
    async with talk(databases.app) as chat:
        await chat.say(lid, "halo")
        heard = await chat.say(lid, "kopi 35rb")
    assert heard == [f"{NEWCOMER_ID.not_saved}\n{REMINDER}"]


async def test_setuju_after_a_reminder_accepts_the_summary_shown_first(
    databases: Databases,
) -> None:
    lid = new_lid()
    async with talk(databases.app) as chat:
        await chat.say(lid, "kopi 35rb")
        await chat.say(lid, "kopi 35rb")
        await chat.say(lid, "setuju")
    assert len(chat.newcomers.told) == 1
    assert await _people(databases) == 1


async def test_a_word_in_another_language_after_the_guide_shows_it_again_in_that_language(
    databases: Databases,
) -> None:
    lid = new_lid()
    async with talk(databases.app) as chat:
        await chat.say(lid, "halo")
        heard = await chat.say(lid, "help")
    assert is_agreement(heard, "en")


async def test_a_reminder_is_not_given_once_the_summary_no_longer_waits(
    databases: Databases,
) -> None:
    """Their "setuju" found the phone on another account: what was shown is used up, so the
    next message shows the summary again rather than pointing to one "setuju" can't accept."""
    someone, lid, phone = await ready_person(databases.app), new_lid(), "628123456700"
    await connect_directly(databases.app, someone, new_lid(), phone=phone)
    async with talk(databases.app) as chat:
        chat.waha.pair(lid, phone)
        await chat.say(lid, "halo")
        await chat.say(lid, "setuju")
        heard = await chat.say(lid, "halo")
    assert is_agreement(heard)


def _guided_state() -> tuple[ChatState, list[float]]:
    """A chat shown the guide in Indonesian at the clock's start."""
    now = [1000.0]
    state = ChatState(clock=lambda: now[0])
    state.show_agreement(CHAT, AgreementShown(CURRENT_VERSION, 1, "id"))
    state.mark_guided(CHAT)
    return state, now


def test_a_stranger_within_ten_minutes_is_due_a_reminder() -> None:
    state, now = _guided_state()
    now[0] += GUIDE_REMINDER_SECONDS - 1
    assert is_reminder_due(state, CHAT, "id")


def test_a_stranger_back_after_ten_minutes_gets_the_whole_guide_again() -> None:
    state, now = _guided_state()
    now[0] += GUIDE_REMINDER_SECONDS
    assert not is_reminder_due(state, CHAT, "id")
