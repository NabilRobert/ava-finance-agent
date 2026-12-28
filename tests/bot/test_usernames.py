"""A Yosan username in the Telegram chat (bot/usernames.py, bot/username_chat.py, D144):
"username citra" sets it, the word alone says it, the question's button uses the suggestion
only while none is set, and a frozen account keeps its name. Yosan is real; Telegram is
faked; the people are made up."""

import uuid
from collections.abc import AsyncGenerator
from datetime import UTC, datetime
from pathlib import Path

import pytest
from sqlalchemy import select, update

from ava.content.tables import users
from bot.button_data import UseUsername
from bot.replies import LINES
from bot.username_lines import USERNAME_LINES

from ..conftest import Databases
from ..support.ava_client import add_person
from ..support.bot_conversation import Conversation, talk_to_bot
from ..support.fake_telegram import last_buttons

EN = USERNAME_LINES["en"]


@pytest.fixture
async def chat(databases: Databases, tmp_path: Path) -> AsyncGenerator[Conversation]:
    async with talk_to_bot(databases, tmp_path) as conversation:
        await conversation.agree_and_set_up()
        yield conversation


def _fresh() -> str:
    return f"t{uuid.uuid4().hex[:12]}"


async def _username(chat: Conversation) -> str | None:
    async with chat.databases.app.connect() as connection:
        return await connection.scalar(
            select(users.c.yosan_username).where(users.c.user_id == await chat.user_id())
        )


async def test_username_with_a_name_sets_it(chat: Conversation) -> None:
    name = _fresh()
    await chat.person.say(f"username {name}")
    assert chat.seen()[-1] == EN.set.format(username=name)
    assert await _username(chat) == name


@pytest.mark.parametrize(
    "typed",
    [
        "a" * 250,
        "@" + "b" * 250,
        "abcdefghijklmnopqrst  kopi 25rb",
        "citra" + " " * 20 + "kopi 25rb",
        "@abcdefghijklmnopqrstu",
    ],
)
async def test_a_very_long_name_gets_the_length_rule_and_sets_nothing(
    chat: Conversation, typed: str
) -> None:
    await chat.person.say(f"username {typed}")
    assert chat.seen()[-1].startswith("A username has 3 to 20 characters")
    assert await _username(chat) is None


async def test_the_command_sets_it_too(chat: Conversation) -> None:
    name = _fresh()
    await chat.person.say(f"/username {name}")
    assert await _username(chat) == name


async def test_the_word_alone_says_how_to_choose_one_with_a_button(chat: Conversation) -> None:
    await chat.person.say("username")
    [suggestion] = [UseUsername.unpack(each).name for each in last_buttons(chat.session)]
    assert chat.seen()[-1] == EN.notice.format(suggestion=suggestion)


async def test_the_word_alone_says_theirs_once_set(chat: Conversation) -> None:
    name = _fresh()
    await chat.person.say(f"username {name}")
    await chat.person.say("username")
    assert chat.seen()[-1] == EN.yours.format(username=name)


async def test_a_taken_name_offers_a_free_one_on_a_button(chat: Conversation) -> None:
    name = _fresh()
    other = await add_person(chat.databases.app)
    async with chat.databases.owner.begin() as connection:
        await connection.execute(
            update(users).where(users.c.user_id == other).values(yosan_username=name)
        )
    await chat.person.say(f"username {name}")
    assert chat.seen()[-1] == EN.taken.format(username=name, suggestion=f"{name}2")
    assert last_buttons(chat.session) == [UseUsername(name=f"{name}2").pack()]


async def test_the_button_sets_the_suggestion_while_none_is_set(chat: Conversation) -> None:
    name = _fresh()
    await chat.person.tap(UseUsername(name=name).pack())
    assert (chat.seen()[-1], await _username(chat)) == (EN.set.format(username=name), name)


async def test_an_old_button_never_changes_a_name_chosen_since(chat: Conversation) -> None:
    chosen = _fresh()
    await chat.person.say(f"username {chosen}")
    await chat.person.tap(UseUsername(name=_fresh()).pack())
    assert (chat.seen()[-1], await _username(chat)) == (EN.yours.format(username=chosen), chosen)


async def test_a_frozen_account_is_told_it_is_paused_and_keeps_none(chat: Conversation) -> None:
    async with chat.databases.owner.begin() as connection:
        await connection.execute(
            update(users)
            .where(users.c.user_id == await chat.user_id())
            .values(frozen_at=datetime.now(UTC))
        )
    await chat.person.say(f"username {_fresh()}")
    assert (chat.seen()[-1], await _username(chat)) == (LINES["en"].frozen, None)
