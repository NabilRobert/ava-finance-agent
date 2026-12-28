"""WhatsApp's words and marks (D69): typed words read in id/en/ja, the bot's layouts turned
into WhatsApp's marks, every line filled, and replies sent from one place only (W1)."""

import ast
from dataclasses import fields
from pathlib import Path

import pytest
from aiogram.utils.formatting import Bold, Code, Italic, Pre, Text, TextLink

from whatsapp.formatting import as_whatsapp
from whatsapp.lines import LINES
from whatsapp.words import Word, read_word, shown

WHATSAPP_SOURCE = Path(__file__).parents[2] / "src" / "whatsapp"


@pytest.mark.parametrize(
    ("text", "word", "language"),
    [
        ("ya", Word.YES, "id"),
        ("Yes!", Word.YES, "en"),
        ("はい", Word.YES, "ja"),
        ("UBAH", Word.EDIT, "id"),
        ("キャンセル", Word.CANCEL, "ja"),
        ("web", Word.WEB, "id"),
        ("help.", Word.HELP, "en"),
    ],
)
def test_a_typed_word_is_read_in_its_language(text: str, word: Word, language: str) -> None:
    typed = read_word(text)
    assert typed is not None
    assert (typed.word, typed.language) == (word, language)


def test_a_word_inside_a_sentence_is_not_a_command() -> None:
    assert read_word("ya ampun kopi 35rb") is None
    assert read_word("ubah kopi susu 25rb") is None  # an edit's filler, not the word "ubah"


def test_hapus_is_not_cancel_so_it_never_sounds_like_deleting_data() -> None:
    assert read_word("hapus") is None


@pytest.mark.parametrize(
    ("asked", "word"),
    [
        ("Bulan ini?", "bulan ini"),
        ("Bulan ini？", "bulan ini"),
        ("sisa?", "sisa"),
        ("per kategori ?", "per kategori"),
        ("this month??", "this month"),
        ("カテゴリ別？", "カテゴリ別"),
    ],
)
def test_a_quick_question_keeps_its_word_with_a_question_mark(asked: str, word: str) -> None:
    """Bug 160: "Bulan ini?" went to the model instead of the quick question."""
    assert read_word(asked) == read_word(word) is not None


@pytest.mark.parametrize("text", ["ya?", "batal?", "simpan?", "web?", "makan?", "??"])
def test_no_other_word_acts_with_a_question_mark(text: str) -> None:
    """ "batal?" asks, it doesn't cancel; "makan?" is still read as any message."""
    assert read_word(text) is None


def test_a_question_mark_alone_is_still_the_help_word() -> None:
    typed = read_word("?")
    assert typed is not None and typed.word is Word.HELP


def test_the_connect_word_carries_its_code_even_with_spaces() -> None:
    typed = read_word("hubungkan 482 913")
    assert typed is not None
    assert (typed.word, typed.code) == (Word.CONNECT, "482913")


def test_the_connect_word_without_a_code_is_not_a_command() -> None:
    assert read_word("HUBUNGKAN") is None


def test_the_shown_word_reads_back_as_the_same_word() -> None:
    for language in LINES:
        for word in (Word.YES, Word.EDIT, Word.CANCEL, Word.WEB, Word.HELP):
            typed = read_word(shown(word, language))
            assert typed is not None and typed.word is word


def test_bold_italic_and_code_become_whatsapps_marks() -> None:
    text = Text(Bold("Saved"), " ", Italic("today"), " ", Code("35.000"))
    assert as_whatsapp(text) == "*Saved* _today_ `35.000`"


def test_spaces_move_outside_a_mark_so_whatsapp_shows_it() -> None:
    assert as_whatsapp(Text("a", Bold(" b "), "c")) == "a *b* c"


def test_marks_count_offsets_past_an_emoji() -> None:
    assert as_whatsapp(Text("✅🎉 ", Bold("Saved"))) == "✅🎉 *Saved*"


def test_a_link_keeps_its_address() -> None:
    assert as_whatsapp(Text(TextLink("Open", url="https://yosan.example"))) == (
        "Open (https://yosan.example)"
    )


def test_a_fixed_width_box_becomes_lines_of_joined_columns() -> None:
    box = Pre("kopi      7 Des    Rp35.000\nbensin    8 Des    Rp50.000")
    assert as_whatsapp(Text(box)) == "kopi · 7 Des · Rp35.000\nbensin · 8 Des · Rp50.000"


def test_every_whatsapp_line_is_written_in_every_language() -> None:
    for language, lines in LINES.items():
        empty = [each.name for each in fields(lines) if not getattr(lines, each.name).strip()]
        assert empty == [], language


def test_only_the_webhook_sends_so_every_message_answers_an_inbound_one() -> None:
    """W1: Yosan never starts a chat. `send_text` is called in webhook.py's reply alone."""
    callers: list[str] = []
    for path in sorted(WHATSAPP_SOURCE.glob("*.py")):
        for node in ast.walk(ast.parse(path.read_text())):
            if isinstance(node, ast.Attribute) and node.attr == "send_text":
                callers.append(path.name)
    assert callers == ["webhook.py"]
