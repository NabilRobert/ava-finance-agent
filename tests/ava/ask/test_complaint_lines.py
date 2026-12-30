"""The lines a complaint gets (D158): each thanks, points to a report the channel's own way,
says who reads it and promises nothing, and every word and button it quotes exists."""

from pathlib import Path
from typing import Final, get_args

import pytest

from ava.ask.complaint_lines import TEXTS, complaint_line
from ava.ask.complaints import ComplaintKind
from ava.ask.money_choice import advises_on_money
from ava.metadata.vocabulary import ChatChannel
from bot.commands import TelegramCommand, typed
from bot.language import Language
from whatsapp.words import WORDS, Word

KINDS: Final[tuple[ComplaintKind, ...]] = get_args(ComplaintKind.__value__)
LANGUAGES: Final[tuple[Language, ...]] = ("id", "en")
CHANNELS: Final = (*ChatChannel, None)
WEB_TEXT: Final = Path(__file__).parents[3] / "web" / "src" / "i18n"
ENTRIES_PAGE: Final = {"id": "Catatan", "en": "Entries"}
REPORT_BUTTON: Final = {"id": "Laporkan / Usulkan", "en": "Report / Suggest"}


def _first_word(word: Word, language: Language) -> str:
    return f"“{WORDS[word][language][0]}”"


@pytest.mark.parametrize("language", LANGUAGES)
@pytest.mark.parametrize("kind", KINDS)
def test_every_line_is_whole_and_ends_with_who_reads_it(
    kind: ComplaintKind, language: Language
) -> None:
    for channel in CHANNELS:
        line = complaint_line(kind, language, channel)
        assert "{" not in line
        assert ". " + line[-len(TEXTS[language].reads_it) :] == ". " + TEXTS[language].reads_it
        assert not advises_on_money(line)
        assert not any(character.isdigit() for character in line)  # no figure to check


@pytest.mark.parametrize("language", LANGUAGES)
@pytest.mark.parametrize("kind", KINDS)
def test_each_chat_is_shown_a_word_it_reads(kind: ComplaintKind, language: Language) -> None:
    whatsapp = complaint_line(kind, language, ChatChannel.WHATSAPP)
    telegram = complaint_line(kind, language, ChatChannel.TELEGRAM)
    assert _first_word(Word.REPORT, language) in whatsapp
    assert f"“{typed(TelegramCommand.REPORT)}”" in telegram


@pytest.mark.parametrize("language", LANGUAGES)
def test_a_wrong_entry_is_told_how_to_fix_it_first(language: Language) -> None:
    whatsapp = complaint_line("wrong", language, ChatChannel.WHATSAPP)
    assert _first_word(Word.EDIT, language) in whatsapp
    assert _first_word(Word.WEB, language) in whatsapp
    assert whatsapp.index(ENTRIES_PAGE[language]) < whatsapp.index(
        _first_word(Word.REPORT, language)
    )
    assert f"“{typed(TelegramCommand.WEB)}”" in complaint_line(
        "wrong", language, ChatChannel.TELEGRAM
    )


@pytest.mark.parametrize("language", LANGUAGES)
def test_the_web_labels_quoted_are_the_web_app_s_own(language: Language) -> None:
    web_text = "".join(path.read_text() for path in (WEB_TEXT / language).glob("*.ts"))
    line = complaint_line("wrong", language, ChatChannel.WEB)
    for label in (ENTRIES_PAGE[language], REPORT_BUTTON[language]):
        assert label in line
        assert f"'{label}'" in web_text


def test_someone_still_reading_yosan_in_japanese_gets_the_english_line() -> None:
    assert complaint_line("wrong", "ja", None) == complaint_line("wrong", "en", None)
