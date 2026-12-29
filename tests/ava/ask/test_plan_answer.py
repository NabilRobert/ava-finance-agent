"""The line Tanya answers a plan question with (src/ava/ask/plan_answer.py, D147): one for
each language and channel, naming the web's own menu label and the chats' own plan word;
None for anything that isn't a plan question, whose secrets stay secrets."""

import re
from pathlib import Path

import pytest

from ava.ask.plan_answer import plan_answer
from ava.metadata.vocabulary import ChatChannel
from ava.parsing.plan_words import PLAN_WORDS
from ava.parsing.sensitive import looks_sensitive
from ava.parsing.typed_words import WordLanguage

LANGUAGES: tuple[WordLanguage, ...] = ("id", "en", "ja")
CHANNELS = (*ChatChannel, None)
WEB_TEXT = Path(__file__).parents[3] / "web" / "src" / "i18n"
PLAN_LABEL = re.compile(r"\bplan: '([^']+)'")  # the menu's item, in app.ts: nav.plan
PRICE_QUESTION = {
    "id": "berapa harga paket pribadi?",
    "en": "how much does the plan cost?",
    "ja": "プランの料金は？",
}


def _web_label(language: str) -> str:
    found = PLAN_LABEL.search((WEB_TEXT / language / "app.ts").read_text(encoding="utf-8"))
    assert found is not None
    return found.group(1)


@pytest.mark.parametrize("language", LANGUAGES)
@pytest.mark.parametrize("channel", CHANNELS)
def test_every_language_and_channel_has_a_whole_line(
    language: str, channel: ChatChannel | None
) -> None:
    line = plan_answer(PRICE_QUESTION[language], language, channel)
    assert line and "{" not in line


@pytest.mark.parametrize("language", LANGUAGES)
def test_the_web_line_names_the_page_as_the_web_menu_shows_it(language: str) -> None:
    line = plan_answer(PRICE_QUESTION[language], language, ChatChannel.WEB) or ""
    assert _web_label(language) in line


@pytest.mark.parametrize("language", LANGUAGES)
@pytest.mark.parametrize("channel", [ChatChannel.TELEGRAM, ChatChannel.WHATSAPP, None])
def test_a_chat_or_no_known_channel_is_told_the_chat_s_plan_word(
    language: WordLanguage, channel: ChatChannel | None
) -> None:
    word = PLAN_WORDS[language][0]
    line = plan_answer(PRICE_QUESTION[language], language, channel) or ""
    assert f"“{word}”" in line or f"「{word}」" in line  # quoted, as a word to send


@pytest.mark.parametrize(
    "question", ["nomor rekening yosan", "rekening yosan", "yosan account number", "ヨサンの口座"]
)
def test_yosan_s_own_account_number_is_answered_with_the_line(question: str) -> None:
    assert plan_answer(question, "id", ChatChannel.WEB) is not None


@pytest.mark.parametrize("message", ["paket", "plan?", "プラン"])
def test_the_plan_named_alone_is_answered_with_the_line(message: str) -> None:
    assert plan_answer(message, "id", ChatChannel.WEB) is not None


@pytest.mark.parametrize(
    "message", ["nomor rekening saya 1234567890", "rekening bca 0123456789", "pin atm 123456"]
)
def test_another_account_number_or_pin_gets_no_line_and_is_still_a_secret(message: str) -> None:
    assert plan_answer(message, "id", ChatChannel.WEB) is None
    assert looks_sensitive(message)


@pytest.mark.parametrize(
    "question", ["pengeluaran bulan ini", "perpanjang stnk", "langganan 40000"]
)
def test_a_question_that_isn_t_about_the_plans_gets_no_line(question: str) -> None:
    assert plan_answer(question, "id", ChatChannel.WEB) is None


def test_an_unknown_language_is_refused_rather_than_answered_in_another() -> None:
    with pytest.raises(ValueError, match="not an answer language"):
        plan_answer("harga paket", "de", ChatChannel.WEB)
