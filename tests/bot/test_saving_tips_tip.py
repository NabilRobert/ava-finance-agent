"""The tip "cara hemat" under a saved entry (D152, D156): its word is a question the saving
tips really read, no plan reader takes first, so it gets the saving tips in both chats,
with plans on and off (bug 249 was "gimana biar hemat" getting a plan line). Made-up people."""

import uuid
from pathlib import Path

import pytest

from ava.ask.router import route_question
from ava.ask.saving_tips import asks_for_saving_tips
from ava.ask.saving_tips_reply import TEXTS
from ava.entries.chat_tip_kinds import ChatTip, known_tips
from ava.metadata.vocabulary import Route
from ava.parsing.payment_words import read_payment_text
from ava.parsing.plan_questions import read_plan_message
from ava.parsing.plan_words import is_plan_word
from bot.language import LANGUAGES, Language
from bot.lines_en import EN
from bot.lines_id import ID
from bot.save_tips import telegram_tip_line
from bot.tip_lines import SAVING_TIPS_EXAMPLES
from whatsapp.context import voice_for
from whatsapp.save_tips import whatsapp_tip

from ..conftest import Databases
from ..support.bot_conversation import talk_to_bot
from ..support.fake_telegram import last_buttons
from ..support.whatsapp_people import connected_person
from ..support.whatsapp_talk import talk

OWN = (uuid.uuid4(), None)


def test_every_language_has_a_saving_tips_question() -> None:
    assert set(SAVING_TIPS_EXAMPLES) == set(LANGUAGES)


@pytest.mark.parametrize("language", ["id", "en"])
def test_the_tip_s_question_asks_for_the_saving_tips(language: Language) -> None:
    question = SAVING_TIPS_EXAMPLES[language]
    assert asks_for_saving_tips(question)
    assert route_question(question, False, OWN, frozenset()).route == Route.SAVING_TIPS


@pytest.mark.parametrize("language", ["id", "en"])
def test_no_plan_reader_takes_the_tip_s_question_first(language: Language) -> None:
    question = SAVING_TIPS_EXAMPLES[language]
    assert not is_plan_word(question)
    assert read_payment_text(question) != "only"
    assert read_plan_message(question) is None


def test_each_chat_words_the_tip_with_its_question() -> None:
    assert telegram_tip_line("saving_tips", "id", ID) == (
        "Tahukah kamu? Mau lebih hemat? Tanya “cara hemat”."
    )
    assert telegram_tip_line("saving_tips", "en", EN) == (
        "Did you know? Want to spend less? Ask “how to save”."
    )
    assert whatsapp_tip("saving_tips", voice_for("id")) == [
        "Tahukah kamu? Mau lebih hemat? Tanya “cara hemat”."
    ]


def test_an_ava_that_knows_the_tip_keeps_it_and_leaves_out_a_newer_one() -> None:
    assert known_tips(["saving_tips", "a_tip_from_a_newer_ava"]) == (ChatTip.SAVING_TIPS,)


@pytest.mark.parametrize("is_paying", [False, True])
async def test_the_tip_s_question_gets_the_saving_tips_on_telegram(
    databases: Databases, tmp_path: Path, is_paying: bool
) -> None:
    async with talk_to_bot(databases, tmp_path, is_paying=is_paying) as conversation:
        await conversation.person.say("/start")
        await conversation.person.tap(last_buttons(conversation.session)[0])
        await conversation.set_up()
        await conversation.person.say(SAVING_TIPS_EXAMPLES["en"])  # this person reads English
        assert TEXTS["en"].nothing_noted in conversation.seen()[-1]


@pytest.mark.parametrize("is_paying", [False, True])
async def test_the_tip_s_question_gets_the_saving_tips_on_whatsapp(
    databases: Databases, is_paying: bool
) -> None:
    _, lid = await connected_person(databases.app)
    async with talk(databases.app, is_paying=is_paying) as chat:
        replies = await chat.say(lid, SAVING_TIPS_EXAMPLES["id"])
    assert any(TEXTS["id"].nothing_noted in reply for reply in replies)
