"""The token estimate (src/ava/limits/pricing.py: estimate_tokens) that embedding costs and
D37's memory budget are measured with: it must never count long text as next to nothing."""

from ava.limits.pricing import CHARACTERS_PER_TOKEN, estimate_tokens


def test_a_long_run_without_spaces_counts_four_characters_a_token() -> None:
    assert estimate_tokens("a" * 2_000) == 2_000 // CHARACTERS_PER_TOKEN


def test_a_long_url_counts_by_its_characters_not_as_one_word() -> None:
    url = "https://example.com/" + "x" * 380  # 400 characters, one "word"
    assert estimate_tokens(url) == 100


def test_ordinary_words_still_count_by_the_word() -> None:
    assert estimate_tokens("kopi teh roti") == 4  # 3 words at 1.3, more than 13 / 4


def test_japanese_still_counts_a_token_a_character() -> None:
    assert estimate_tokens("今日の支出") == 5
