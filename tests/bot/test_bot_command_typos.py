"""A command with one wrong letter on Telegram (D158): "lapot" and "/lapot" are asked about
and run nothing, last of all: an entry, a name waited for and a report being written come
first, a real word goes on as before, and a word near no command gets what it always got."""

from collections.abc import AsyncGenerator
from pathlib import Path

import pytest

from ava.content.tables import entry_drafts
from bot.report_lines import EN as REPORT_EN
from bot.typo_lines import typo_question

from ..conftest import Databases
from ..support.bot_conversation import Conversation, talk_to_bot
from ..support.fake_telegram import last_buttons

REPORT_ASKED = "Did you mean “/lapor”? Reply “/lapor” to report a problem or suggest an idea."
HELP_ASKED = "Did you mean “bantuan”? Reply “bantuan” to see everything Yosan can do."
QUESTION_START = "Did you mean"


@pytest.fixture
async def talk(databases: Databases, tmp_path: Path) -> AsyncGenerator[Conversation]:
    async with talk_to_bot(databases, tmp_path, is_reports_on=True) as conversation:
        await conversation.agree_and_set_up()
        yield conversation


async def _replies(talk: Conversation, text: str) -> list[str]:
    before = len(talk.seen())
    await talk.person.say(text)
    return talk.seen()[before:]


@pytest.mark.parametrize(
    ("typed", "asked"),
    [
        ("lapot", REPORT_ASKED),
        ("/lapot", REPORT_ASKED),
        ("reprot", REPORT_ASKED),
        ("bantuna", HELP_ASKED),
        ("/bantuna", HELP_ASKED),
    ],
)
async def test_a_command_with_one_wrong_letter_is_asked_about(
    talk: Conversation, typed: str, asked: str
) -> None:
    assert await _replies(talk, typed) == [asked]


async def test_the_command_is_not_run_on_the_guess(talk: Conversation) -> None:
    await talk.person.say("/lapot")
    replies = await _replies(talk, "coffee 35000")
    assert await talk.count(entry_drafts) == 1  # no report took it as its text
    assert REPORT_EN.confirm.format(text="coffee 35000") not in replies


async def test_the_answer_it_asks_for_opens_the_report(talk: Conversation) -> None:
    await talk.person.say("lapot")
    assert await _replies(talk, "/lapor") == [REPORT_EN.ask_kind]


@pytest.mark.parametrize("word", ["lapar", "rapor", "repot", "bantuin", "setings"])
async def test_a_real_word_or_one_telegram_has_no_command_for_is_not_asked_about(
    talk: Conversation, word: str
) -> None:
    replies = await _replies(talk, word)
    assert replies and not any(QUESTION_START in reply for reply in replies)


async def test_an_amount_beside_it_makes_it_an_entry(talk: Conversation) -> None:
    replies = await _replies(talk, "lapot 20rb")
    assert not any(QUESTION_START in reply for reply in replies)
    assert await talk.count(entry_drafts) == 1


async def test_a_name_waited_for_takes_the_word_as_the_name(talk: Conversation) -> None:
    await talk.person.say("25rb")
    [card] = await _replies(talk, "lapot")
    assert "lapot" in card.lower() and QUESTION_START not in card


async def test_a_report_being_written_takes_the_word_as_its_text(talk: Conversation) -> None:
    await talk.person.say("/lapor")
    kind = next(data for data in last_buttons(talk.session) if data.startswith("rpk:bug"))
    await talk.person.tap(kind)
    assert await _replies(talk, "lapot") == [REPORT_EN.confirm.format(text="lapot")]


@pytest.mark.parametrize("typed", ["lapot", "/lapot"])
async def test_a_report_waiting_for_send_is_not_asked_over(talk: Conversation, typed: str) -> None:
    await talk.person.say("/lapor")
    kind = next(data for data in last_buttons(talk.session) if data.startswith("rpk:bug"))
    await talk.person.tap(kind)
    await talk.person.say("The total is late")
    assert not any(QUESTION_START in reply for reply in await _replies(talk, typed))


async def test_a_command_near_none_still_gets_no_reply(talk: Conversation) -> None:
    assert await _replies(talk, "/nonsense") == []


async def test_with_reports_off_lapor_is_not_offered(databases: Databases, tmp_path: Path) -> None:
    async with talk_to_bot(databases, tmp_path) as talk:
        await talk.agree_and_set_up()
        assert await _replies(talk, "/lapot") == []
        assert not any(QUESTION_START in reply for reply in await _replies(talk, "lapot"))
        assert await _replies(talk, "bantuna") == [HELP_ASKED]


async def test_someone_who_has_not_accepted_the_agreement_is_shown_it_instead(
    databases: Databases, tmp_path: Path
) -> None:
    async with talk_to_bot(databases, tmp_path, is_reports_on=True) as talk:
        replies = [*await _replies(talk, "lapot"), *await _replies(talk, "/lapot")]
    assert replies  # the agreement
    assert not any(QUESTION_START in reply for reply in replies)


def test_someone_still_reading_yosan_in_japanese_gets_the_english_line() -> None:
    assert typo_question("lapot", "ja", {"report": "/lapor"}) == REPORT_ASKED
