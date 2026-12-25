"""The words typed in place of a button, read the same way by Ava and every front end."""

import pytest

from ava.parsing.typed_words import (
    CANCEL_WORDS,
    HELP_WORDS,
    NEVER_A_NAME,
    is_cancel_word,
    is_help_word,
    is_never_a_name,
    normal_word,
    opens_a_question,
)
from whatsapp.words import WORDS, Word

FULL_WIDTH_BATAL = "\uff22\uff21\uff34\uff21\uff2c"  # "BATAL" as a Japanese keyboard types it
FULL_WIDTH_UBAH = "\uff55\uff42\uff41\uff48"  # "ubah"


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


def _whatsapp_spellings() -> set[str]:
    """Every spelling of WhatsApp's typed words, as normal_word reads it, but slash commands
    and anything with a digit: those are never a name anyway."""
    spellings = {
        normal_word(spelling)
        for by_language in WORDS.values()
        for language_spellings in by_language.values()
        for spelling in language_spellings
    }
    return {spelling for spelling in spellings if "/" not in spelling and not _has_digit(spelling)}


def _has_digit(spelling: str) -> bool:
    return any(character.isdigit() for character in spelling)


def test_every_whatsapp_typed_word_is_never_a_name() -> None:
    assert _whatsapp_spellings() - NEVER_A_NAME == set()


@pytest.mark.parametrize("typed", ["Ya!", "SIMPAN", "topik baru", FULL_WIDTH_UBAH])
def test_a_typed_word_is_never_a_name_whatever_its_case_or_width(typed: str) -> None:
    assert is_never_a_name(typed)


@pytest.mark.parametrize("typed", ["kopi", "ya ampun mahal", "simpan pinjam"])
def test_a_typed_word_inside_a_longer_message_can_still_name(typed: str) -> None:
    assert not is_never_a_name(typed)


@pytest.mark.parametrize(
    "typed",
    ["apa?", "berapa?", "maksudnya?", "brp pengeluaran bulan ini", "gimana keuanganku",
     "kenapa boros", "apakah aku boros", "saldo", "cek saldo", "sisa uang", "laporan",
     "pengeluaranku", "ringkasan"],
)  # fmt: skip
def test_a_message_that_opens_with_a_question_or_report_word_opens_a_question(typed: str) -> None:
    assert opens_a_question(typed)


@pytest.mark.parametrize("typed", ["kopi", "cek", "cek darah", "isi saldo gopay", "?"])
def test_a_name_does_not_open_a_question(typed: str) -> None:
    assert not opens_a_question(typed)
