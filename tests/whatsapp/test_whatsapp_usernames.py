"""A Yosan username in the WhatsApp chat (whatsapp/usernames.py, D144): someone on WhatsApp
alone is asked once under their next reply, "username citra" sets one, an open question
stays open while they do, and a photo's caption is never the word. Made-up people."""

import uuid

import pytest
from sqlalchemy import select, update

from ava.content.tables import users
from bot.username_lines import USERNAME_LINES
from whatsapp.setup_lines import ID as SETUP_ID

from ..conftest import Databases
from ..support.whatsapp_fixtures import new_lid, photo_event
from ..support.whatsapp_people import TELEGRAM_ID, connected_person
from ..support.whatsapp_talk import talk

ID = USERNAME_LINES["id"]


def _fresh() -> str:
    return f"w{uuid.uuid4().hex[:12]}"


async def _without_username(databases: Databases, *, has_telegram: bool) -> tuple[uuid.UUID, str]:
    """A connected person who never chose a username: their id and the chat's LID."""
    telegram = TELEGRAM_ID if has_telegram else None
    user_id, lid = await connected_person(databases.app, telegram_user_id=telegram)
    async with databases.owner.begin() as connection:
        is_theirs = users.c.user_id == user_id
        await connection.execute(update(users).where(is_theirs).values(yosan_username=None))
    return user_id, lid


async def _username(databases: Databases, user_id: uuid.UUID) -> str | None:
    async with databases.app.connect() as connection:
        query = select(users.c.yosan_username).where(users.c.user_id == user_id)
        return await connection.scalar(query)


async def test_someone_on_whatsapp_alone_is_asked_under_their_next_reply_once(
    databases: Databases,
) -> None:
    _, lid = await _without_username(databases, has_telegram=False)
    async with talk(databases.app) as chat:
        first = await chat.say(lid, "bantuan")
        second = await chat.say(lid, "bantuan")
    notice_start = ID.notice.split("{suggestion}")[0]
    assert first[-1].startswith(notice_start)
    assert "username rina" in first[-1]
    assert all(not text.startswith(notice_start) for text in second)


async def test_username_with_a_name_sets_it(databases: Databases) -> None:
    user_id, lid = await connected_person(databases.app)
    name = _fresh()
    async with talk(databases.app) as chat:
        answered = await chat.say(lid, f"username {name}")
    assert answered[-1] == ID.set.format(username=name)
    assert await _username(databases, user_id) == name


@pytest.mark.parametrize(
    "typed", ["a" * 250, "abcdefghijklmnopqrst  kopi 25rb", "citra" + " " * 20 + "kopi 25rb"]
)
async def test_a_name_too_long_or_with_more_words_gets_the_length_rule(
    databases: Databases, typed: str
) -> None:
    user_id, lid = await _without_username(databases, has_telegram=True)
    async with talk(databases.app) as chat:
        answered = await chat.say(lid, f"username {typed}")
    assert answered[-1].startswith("Username harus 3")
    assert await _username(databases, user_id) is None


async def test_the_setups_question_stays_open_while_a_username_is_set(
    databases: Databases,
) -> None:
    lid, name = new_lid(), _fresh()
    async with talk(databases.app) as chat:
        await chat.say(lid, "halo")
        await chat.say(lid, "setuju")
        set_answer = await chat.say(lid, f"username {name}")
        [after] = await chat.say(lid, "2")  # Bahasa Indonesia, the question still open
    assert set_answer[-1] == ID.set.format(username=name)
    assert after.startswith(SETUP_ID.currency_question)


async def test_someone_new_is_asked_under_the_welcome_not_mid_setup(databases: Databases) -> None:
    lid = new_lid()
    async with talk(databases.app) as chat:
        await chat.say(lid, "halo")
        await chat.say(lid, "setuju")
        mid_setup = await chat.say(lid, "2")  # Bahasa Indonesia
        closing = await chat.say(lid, "nanti")
    notice_start = ID.notice.split("{suggestion}")[0]
    assert all(not text.startswith(notice_start) for text in mid_setup)
    assert closing[-1].startswith(notice_start)


async def test_a_photos_caption_is_never_the_username_word(databases: Databases) -> None:
    user_id, lid = await _without_username(databases, has_telegram=True)
    async with talk(databases.app) as chat:
        await chat.send(photo_event(lid, f"username {_fresh()}", "image/jpeg"))
    assert await _username(databases, user_id) is None
