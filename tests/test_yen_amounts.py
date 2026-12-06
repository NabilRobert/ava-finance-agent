"""Yen as a specification: which marks make an amount yen, and what still asks.

read_message is the currency-aware reader. parse_message is what today's
rupiah-only callers use, so it must keep refusing yen until the person's home
currency is built.
"""

import pytest

from ava.parsing.amount import (
    MAX_ENTRY_YEN,
    AmbiguityReason,
    Ambiguous,
    Currency,
    parse_amount,
)
from ava.parsing.message import (
    AmbiguousEntry,
    Direction,
    ParsedEntry,
    parse_message,
    read_message,
)
from ava.parsing.sensitive import looks_sensitive

FULL_WIDTH_YEN_SIGN = "￥"  # What Japanese keyboards type for ¥.


def written(text: str) -> ParsedEntry:
    result = read_message(text)
    assert isinstance(result, ParsedEntry)
    return result


def asked(text: str) -> AmbiguousEntry:
    result = read_message(text)
    assert isinstance(result, AmbiguousEntry)
    return result


def test_yen_mark_after_the_number_sets_jpy() -> None:
    entry = written("ramen 1200 yen")
    assert (entry.amount_minor, entry.currency) == (1_200, Currency.JPY)


def test_yen_sign_before_the_number_sets_jpy() -> None:
    entry = written("ramen ¥1200")
    assert (entry.amount_minor, entry.currency) == (1_200, Currency.JPY)


def test_kanji_yen_mark_glued_to_grouped_digits_sets_jpy() -> None:
    entry = written("kopi 1,200円")
    assert (entry.amount_minor, entry.currency) == (1_200, Currency.JPY)


def test_jpy_code_before_the_number_with_a_space_sets_jpy() -> None:
    entry = written("JPY 980 kopi")
    assert (entry.amount_minor, entry.currency) == (980, Currency.JPY)


def test_full_width_yen_sign_sets_jpy() -> None:
    entry = written(f"makan {FULL_WIDTH_YEN_SIGN}1500")
    assert (entry.amount_minor, entry.currency) == (1_500, Currency.JPY)


@pytest.mark.parametrize("text", ["makan 1200 Yen", "makan 1200 YEN", "makan Jpy1200"])
def test_yen_mark_is_read_in_any_case(text: str) -> None:
    assert written(text).currency is Currency.JPY


@pytest.mark.parametrize(
    "text", ["makan Rp25.000", "makan IDR 25000", "makan 25000 rupiah", "makan lima ribu rupiah"]
)
def test_rupiah_mark_sets_idr(text: str) -> None:
    assert written(text).currency is Currency.IDR


@pytest.mark.parametrize("text", ["makan Rp25rb", "makan 25.000 rupiah"])
def test_a_rupiah_mark_is_written_down_not_implied(text: str) -> None:
    assert not written(text).is_currency_implied


@pytest.mark.parametrize("text", ["makan 25rb", "makan lima ribu", "makan goceng"])
def test_rupiah_shorthand_with_no_mark_is_implied_rupiah(text: str) -> None:
    entry = written(text)
    assert (entry.currency, entry.is_currency_implied) == (Currency.IDR, True)


def test_plain_digits_with_no_mark_have_no_currency() -> None:
    entry = written("makan 25000")
    assert (entry.currency, entry.is_currency_implied) == (None, False)


def test_one_rupiah_mark_among_several_amounts_makes_none_implied() -> None:
    entry = asked("kopi Rp25rb roti 10rb")
    assert (entry.currency, entry.is_currency_implied) == (Currency.IDR, False)


def test_a_small_yen_amount_needs_no_unit() -> None:
    assert written("kopi ¥150").amount_minor == 150


def test_a_small_bare_number_still_asks_because_the_minimum_is_rupiah_only() -> None:
    assert asked("kopi 150").ambiguity.reason is AmbiguityReason.BELOW_MIN_UNITLESS


@pytest.mark.parametrize("text", ["35rb yen", "¥2jt", "¥1,5k", "lima ribu yen", "goceng yen"])
def test_rupiah_shorthand_with_a_yen_mark_asks_without_guessing(text: str) -> None:
    assert asked(text).ambiguity == Ambiguous(AmbiguityReason.UNCLEAR_CURRENCY)


def test_a_rupiah_and_a_yen_mark_on_one_amount_ask() -> None:
    assert asked("rp 1200 yen").ambiguity.reason is AmbiguityReason.UNCLEAR_CURRENCY


def test_a_yen_sign_glued_to_a_word_asks_instead_of_writing_rupiah() -> None:
    assert asked("makan¥1200").ambiguity.reason is AmbiguityReason.UNCLEAR_CURRENCY


def test_yen_with_a_fraction_asks() -> None:
    assert asked("¥12,50").ambiguity.reason is AmbiguityReason.NOT_WHOLE


def test_a_signed_yen_amount_asks() -> None:
    assert asked("¥-500").ambiguity.reason is AmbiguityReason.SIGNED_AMOUNT


def test_yen_at_its_limit_is_written() -> None:
    assert written(f"¥{MAX_ENTRY_YEN}").amount_minor == MAX_ENTRY_YEN


def test_yen_over_its_limit_is_refused() -> None:
    entry = asked(f"¥{MAX_ENTRY_YEN + 1}")
    assert entry.ambiguity == Ambiguous(AmbiguityReason.OVER_LIMIT)


def test_a_yen_reading_over_the_yen_limit_is_not_offered() -> None:
    # 10.000,500 reads as 10,000.5 or 10,000,500: one isn't whole, the other is over the cap.
    entry = asked("¥10.000,500")
    assert entry.ambiguity == Ambiguous(AmbiguityReason.UNCLEAR_SEPARATORS)


@pytest.mark.parametrize("text", ["netflix $10", "100 usd", "50 ringgit", "$5 dan ¥500"])
def test_other_currencies_are_still_refused(text: str) -> None:
    assert asked(text).ambiguity.reason is AmbiguityReason.FOREIGN_CURRENCY


def test_several_yen_amounts_ask_with_each_reading_in_yen() -> None:
    entry = asked("kopi 500 yen roti 300 yen")
    assert entry.ambiguity == Ambiguous(AmbiguityReason.SEVERAL_AMOUNTS, (500, 300))
    assert entry.currency is Currency.JPY


def test_the_yen_mark_stays_out_of_the_description() -> None:
    assert written("800 yen makan siang").description == "makan siang"


def test_a_yen_entry_reads_its_direction_from_the_words() -> None:
    assert written("gaji 250.000 yen").direction is Direction.INCOME


def test_parse_message_refuses_yen_for_rupiah_only_callers() -> None:
    entry = parse_message("ramen ¥1200")
    assert isinstance(entry, AmbiguousEntry)
    assert entry.ambiguity == Ambiguous(AmbiguityReason.FOREIGN_CURRENCY)


@pytest.mark.parametrize("text", ["35rb yen", "goceng yen", "makan¥1200"])
def test_parse_message_refuses_an_unclear_currency_as_foreign(text: str) -> None:
    entry = parse_message(text)
    assert isinstance(entry, AmbiguousEntry)
    assert entry.ambiguity == Ambiguous(AmbiguityReason.FOREIGN_CURRENCY)


def test_parse_message_passes_an_unmarked_amount_through_for_rupiah() -> None:
    entry = parse_message("makan 25000")
    assert isinstance(entry, ParsedEntry)
    assert (entry.amount_rupiah, entry.currency) == (25_000, None)


def test_amount_rupiah_refuses_a_yen_entry() -> None:
    entry = written("ramen ¥1200")
    with pytest.raises(ValueError, match="yen"):
        _ = entry.amount_rupiah


def test_parse_amount_refuses_yen_for_the_rupiah_only_correction() -> None:
    assert parse_amount("¥1200") == Ambiguous(AmbiguityReason.FOREIGN_CURRENCY)


@pytest.mark.parametrize(
    "text", ["bayar ¥ 4111 1111 1111 1111", "bayar 4111111111111111 yen", "4111-1111-1111-1111円"]
)
def test_a_card_number_with_a_yen_mark_is_still_refused_as_sensitive(text: str) -> None:
    assert looks_sensitive(text)
