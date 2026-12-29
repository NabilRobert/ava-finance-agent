"""The first setup in Telegram (D43): offered once after approval, every answer a button,
the answers kept, "Later" keeping what was answered, and a chosen language then used."""

from collections.abc import AsyncGenerator
from pathlib import Path

import pytest
from aiogram.types import InlineKeyboardMarkup
from sqlalchemy import Row, select

from ava.content.tables import users
from bot import language
from bot.lines_en import EN
from bot.lines_ja import JA

from ..conftest import Databases
from ..support.bot_conversation import Conversation, talk_to_bot
from ..support.fake_telegram import last_buttons

LATER = "setup:later"


@pytest.fixture
async def talk(databases: Databases, tmp_path: Path) -> AsyncGenerator[Conversation]:
    async with talk_to_bot(databases, tmp_path) as conversation:
        yield conversation


async def _approved_not_set_up(talk: Conversation) -> None:
    await talk.person.say("/start")
    await talk.person.tap(last_buttons(talk.session)[0])  # "I agree"
    await talk.set_up(is_set_up=False)


def _buttons_under(talk: Conversation, text: str) -> list[str]:
    """The callback data of the buttons under the message with this text."""
    for method in talk.session.sent:
        markup = getattr(method, "reply_markup", None)
        if getattr(method, "text", None) == text and isinstance(markup, InlineKeyboardMarkup):
            return [str(button.callback_data) for row in markup.inline_keyboard for button in row]
    return []


async def _settings(talk: Conversation) -> Row[*tuple[object, ...]]:
    """Their setup columns, read by name."""
    async with talk.databases.owner.connect() as connection:
        return (
            await connection.execute(
                select(
                    users.c.language,
                    users.c.language_chosen,
                    users.c.home_currency,
                    users.c.summary_enabled,
                    users.c.summary_time,
                    users.c.time_zone,
                    users.c.setup_done_at,
                )
            )
        ).one()


async def test_the_first_message_after_approval_offers_the_setup_and_is_still_read(
    talk: Conversation,
) -> None:
    await _approved_not_set_up(talk)
    await talk.person.say("kopi 25rb")
    assert EN.setup_language_question in talk.seen()
    assert "kopi" in talk.seen()[-1].lower()  # the draft card still comes


async def test_the_setup_is_offered_once_not_with_every_message(talk: Conversation) -> None:
    await _approved_not_set_up(talk)
    await talk.person.say("kopi 25rb")
    await talk.person.say("teh 10rb")
    assert talk.seen().count(EN.setup_language_question) == 1


@pytest.mark.usefixtures("japanese_on")
async def test_every_step_is_a_button_and_the_answers_are_kept(talk: Conversation) -> None:
    await _approved_not_set_up(talk)
    await talk.person.say("kopi 25rb")
    assert _buttons_under(talk, EN.setup_language_question) == [
        "setup:en",
        "setup:id",
        "setup:ja",
        LATER,
    ]
    await talk.person.tap("setup:ja")
    assert last_buttons(talk.session) == ["setup:ja|IDR", "setup:ja|JPY", f"{LATER}|ja"]
    await talk.person.tap("setup:ja|JPY")
    await talk.person.tap("setup:ja|JPY|2100")
    assert last_buttons(talk.session)[:4] == [
        "setup:ja|JPY|2100|WIB",
        "setup:ja|JPY|2100|WITA",
        "setup:ja|JPY|2100|WIT",
        "setup:ja|JPY|2100|JST",
    ]
    await talk.person.tap("setup:ja|JPY|2100|JST")
    saved = await _settings(talk)
    assert (saved.language, saved.language_chosen, saved.home_currency) == ("ja", True, "JPY")
    assert (saved.summary_time.isoformat(), saved.time_zone) == ("21:00:00", "Asia/Tokyo")
    assert talk.seen()[-1] == JA.setup_done


@pytest.mark.usefixtures("japanese_on")
async def test_a_chosen_language_is_the_one_the_bot_answers_in(talk: Conversation) -> None:
    await _approved_not_set_up(talk)
    await talk.person.say("kopi 25rb")
    for answer in ("setup:ja", "setup:ja|IDR", "setup:ja|IDR|off", "setup:ja|IDR|off|WIB"):
        await talk.person.tap(answer)
    language.forget_all_chosen()  # as after a restart: the bot learns it again from Ava
    await talk.person.say("/start")  # Telegram still says English
    assert JA.welcome.split("（")[0] in talk.seen()[-1]
    assert (await _settings(talk)).summary_enabled is False


async def test_later_keeps_what_was_answered_and_stops_the_setup(talk: Conversation) -> None:
    await _approved_not_set_up(talk)
    await talk.person.say("kopi 25rb")
    await talk.person.tap("setup:id")
    await talk.person.tap(f"{LATER}|id")
    saved = await _settings(talk)
    assert (saved.language, saved.home_currency, saved.setup_done_at is not None) == (
        "id",
        "IDR",
        True,
    )


async def test_buttons_this_bot_didnt_send_are_ignored(talk: Conversation) -> None:
    await _approved_not_set_up(talk)
    await talk.person.say("kopi 25rb")
    before = talk.seen()
    await talk.person.tap("setup:fr")
    await talk.person.tap("setup:en|EUR")
    assert talk.seen() == before  # no question moved on
    assert (await _settings(talk)).setup_done_at is None
