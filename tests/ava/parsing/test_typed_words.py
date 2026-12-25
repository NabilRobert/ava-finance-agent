"""The words typed in place of a button, read the same way by Ava and every front end."""

import pytest

from ava.parsing.typed_words import CANCEL_WORDS, HELP_WORDS, is_cancel_word, is_help_word
from whatsapp.words import WORDS, Word

FULL_WIDTH_BATAL = "\uff22\uff21\uff34\uff21\uff2c"  # "BATAL" as a Japanese keyboard types it


@pytest.mark.parametrize("typed", ["batal", "Batal!", " batal. ", FULL_WIDTH_BATAL, "キャンセル"])
def test_a_cancel_word_is_read_with_its_case_width_and_final_mark_aside(typed: str) -> None:
    assert is_cancel_word(typed)


def test_a_cancel_word_inside_an_entry_is_not_a_cancel() -> None:
    assert not is_cancel_word("batal beli kopi 20rb")


def test_the_help_word_is_read_like_the_cancel_word() -> None:
    assert is_help_word("Bantuan!")


def test_whatsapp_reads_the_same_cancel_and_help_words_as_ava() -> None:
    assert WORDS[Word.CANCEL] is CANCEL_WORDS
    for language, spellings in HELP_WORDS.items():  # WhatsApp adds /help, /start and "?"
        assert set(spellings) <= set(WORDS[Word.HELP][language])
