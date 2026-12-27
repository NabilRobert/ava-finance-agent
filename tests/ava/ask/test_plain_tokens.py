"""D125: the question is split into known words, or found to hold one that isn't."""

from ava.ask.plain_tokens import Token, lexicon_with, tokens_of


def test_the_longest_phrase_wins() -> None:
    assert tokens_of("bulan lalu") == [Token("period", "last_month")]


def test_indonesian_suffixes_are_allowed_after_a_word() -> None:
    assert tokens_of("pengeluaranku") == [Token("measure", "spending")]
    assert tokens_of("sisanya") == [Token("measure", "left")]


def test_fillers_and_punctuation_are_dropped() -> None:
    assert tokens_of("berapa ya, pengeluaran?!") == [
        Token("how_much"),
        Token("measure", "spending"),
    ]


def test_japanese_is_matched_without_spaces() -> None:
    assert tokens_of("今月の支出") == [Token("period", "this_month"), Token("measure", "spending")]


def test_japanese_month_and_year_digits_are_read() -> None:
    assert tokens_of("2025年12月") == [Token("year", 2025), Token("month", 12)]


def test_a_count_takes_a_japanese_counter() -> None:
    assert tokens_of("3つ") == [Token("count", 3)]


def test_digits_glued_to_letters_are_unknown() -> None:
    assert tokens_of("25rb") is None


def test_full_width_text_is_read_as_plain() -> None:
    full_width_top_3 = "\uff34\uff2f\uff30 \uff13"
    assert tokens_of(full_width_top_3) == [Token("measure", "biggest"), Token("count", 3)]


def test_an_unknown_word_makes_the_whole_question_unknown() -> None:
    assert tokens_of("pengeluaran kopi") is None


def test_an_own_category_joins_the_words() -> None:
    lexicon = lexicon_with(["Kopi  Kantor"])
    assert tokens_of("kopi kantor", lexicon) == [Token("category", "Kopi  Kantor")]


def test_an_own_category_clashing_with_a_table_word_is_ambiguous() -> None:
    lexicon = lexicon_with(["Sisa"])
    assert tokens_of("sisa", lexicon) == [Token("ambiguous")]


def test_an_own_category_named_like_a_built_in_stays_that_category() -> None:
    lexicon = lexicon_with(["Makan"])
    assert tokens_of("makan", lexicon) == [Token("category", "Makan")]


def test_an_empty_own_category_name_is_ignored() -> None:
    assert tokens_of("sisa", lexicon_with(["  "])) == [Token("measure", "left")]


def test_a_digit_int_cannot_read_is_an_unknown_word_not_a_crash() -> None:
    new_tai_lue_digit_one = "\u19da"  # str.isdigit() is True, int() raises
    assert tokens_of(f"top {new_tai_lue_digit_one}") is None
