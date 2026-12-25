"""WhatsApp's help lists every word, and Telegram's commands work as words (bug hunt 113).

WhatsApp has no command menu, so help is the only place a person finds the words; a word
help leaves out is a word nobody knows. Slash forms never reach Ask, as on Telegram.
"""

import pytest
from sqlalchemy import func, select

from ava.content.chat_tables import chat_messages
from bot.language import Language
from bot.lines_id import ID as BOT_ID
from whatsapp.context import Voice
from whatsapp.help_lines import HELP_LINES, HelpGroup
from whatsapp.help_lines import ID as HELP_ID
from whatsapp.help_list import HELP_GROUPS, help_text
from whatsapp.lines import ID as OWN_ID
from whatsapp.newcomer_guide import reminder_text
from whatsapp.words import WORDS, Word, read_word

from ..conftest import Databases
from ..support.whatsapp_fixtures import new_lid
from ..support.whatsapp_people import connected_person
from ..support.whatsapp_talk import is_agreement, talk

HELP_LENGTH_BUDGET = 2_000  # about two phone screens: one message, read without scrolling far


async def _thread_rows(databases: Databases) -> int:
    async with databases.owner.connect() as connection:
        return await connection.scalar(select(func.count()).select_from(chat_messages)) or 0


def test_every_word_has_one_place_in_help() -> None:
    placed = [word for _, words in HELP_GROUPS for word in words]
    assert sorted(placed) == sorted(Word)  # each once: none missing, none twice


@pytest.mark.parametrize("language", ["id", "en", "ja"])
def test_every_word_and_group_is_described_in_every_language(language: Language) -> None:
    lines = HELP_LINES[language]
    assert set(lines.describe) == set(Word)
    assert set(lines.titles) == set(HelpGroup)
    assert all(text.strip() for text in [*lines.describe.values(), *lines.titles.values()])


@pytest.mark.parametrize("language", ["id", "en", "ja"])
def test_help_names_every_word_in_the_persons_language_and_fits_a_phone(language: Language) -> None:
    text = help_text(Voice(language), is_reports_on=True)
    for word in Word:
        assert f"*{WORDS[word][language][0]}*" in text, word
    assert len(text) <= HELP_LENGTH_BUDGET


def test_help_shows_a_words_telegram_command_beside_it() -> None:
    text = help_text(Voice("id"), is_reports_on=True)
    assert "• *hapus data* · */delete*:" in text
    assert "• *bantuan* · */help* · */start*:" in text


def test_help_leaves_out_lapor_while_reports_are_off() -> None:
    assert "*lapor*" not in help_text(Voice("id"), is_reports_on=False)


@pytest.mark.parametrize(
    "text", ["/help", "/start", "?", "/foo", "/summary", "/", "//new", "/😀", "/ new", "/35rb"]
)
def test_a_slash_command_or_a_question_mark_is_help_and_names_no_language(text: str) -> None:
    typed = read_word(text)
    assert typed is not None and typed.word is Word.HELP and not typed.names_language


@pytest.mark.parametrize(
    ("text", "word"),
    [
        ("/web", Word.WEB),
        ("/lapor", Word.REPORT),
        ("/delete", Word.DELETE),
        ("/undo", Word.UNDO),
        ("/summary off", Word.SUMMARY_OFF),
        ("/summary on", Word.SUMMARY_ON),
        ("/new", Word.NEW_TOPIC),
        ("/aset", Word.NOT_ON_WHATSAPP),
        ("/sheet", Word.NOT_ON_WHATSAPP),
        ("/new@yosan_bot", Word.NEW_TOPIC),  # Telegram's group form names the bot
        ("/summary@yosan_bot off", Word.SUMMARY_OFF),
        ("/new please", Word.NEW_TOPIC),  # as Telegram, what follows a command is ignored
    ],
)
def test_telegrams_commands_are_read_as_the_same_words(text: str, word: Word) -> None:
    typed = read_word(text)
    assert typed is not None and typed.word is word


def test_a_slash_inside_a_message_is_no_command() -> None:
    assert read_word("kopi 2/3 gelas") is None


def test_topik_baru_names_its_language() -> None:
    typed = read_word("topik baru")
    assert typed is not None and typed.word is Word.NEW_TOPIC and typed.language == "id"
    assert typed.names_language


@pytest.mark.parametrize("text", ["bantuan", "/help", "/start", "?"])
async def test_bantuan_slash_help_start_and_a_question_mark_bring_the_whole_list(
    databases: Databases, text: str
) -> None:
    _, lid = await connected_person(databases.app)
    async with talk(databases.app) as chat:
        heard = await chat.say(lid, text)
    assert heard == [help_text(Voice("id", has_web_link=True), is_reports_on=False)]
    assert await _thread_rows(databases) == 0  # never Ask


@pytest.mark.parametrize("text", ["/foo", "/summary", "lapor", "/lapor"])
async def test_an_unknown_command_or_lapor_while_reports_are_off_gets_help_never_ask(
    databases: Databases, text: str
) -> None:
    _, lid = await connected_person(databases.app)
    async with talk(databases.app) as chat:
        [heard] = await chat.say(lid, text)
    assert heard.startswith(HELP_ID.heading)
    assert await _thread_rows(databases) == 0


@pytest.mark.parametrize("text", ["/aset", "/sheet"])
async def test_aset_and_sheet_say_they_come_to_whatsapp_later(
    databases: Databases, text: str
) -> None:
    _, lid = await connected_person(databases.app)
    async with talk(databases.app) as chat:
        heard = await chat.say(lid, text)
    assert heard == [OWN_ID.not_on_whatsapp]


@pytest.mark.parametrize("text", ["topik baru", "/new"])
async def test_topik_baru_starts_a_new_ask_topic(databases: Databases, text: str) -> None:
    _, lid = await connected_person(databases.app)
    async with talk(databases.app) as chat:
        heard = await chat.say(lid, text)
    assert heard == [BOT_ID.new_topic]
    assert await _thread_rows(databases) == 1  # Ava's topic marker, as Telegram's /new


async def test_a_strangers_slash_help_keeps_the_language_they_were_shown(
    databases: Databases,
) -> None:
    """ "/help" names no language, so an English stranger isn't switched to Indonesian."""
    lid = new_lid()
    async with talk(databases.app) as chat:
        guided = await chat.say(lid, "help")
        again = await chat.say(lid, "/help")
    assert is_agreement(guided, "en")
    assert again == [reminder_text(Voice("en"), has_sent_an_entry=False)]
