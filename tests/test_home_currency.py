"""The home currency as a specification (D39): what plain digits and ✏️ corrections become."""

import pytest

from ava.parsing.amount import MAX_ENTRY_YEN, AmbiguityReason, Ambiguous, Currency
from ava.parsing.home_currency import (
    MAX_ENTRY_BY_CURRENCY,
    apply_home_currency,
    parse_amount_in,
)
from ava.parsing.message import AmbiguousEntry, ParsedEntry, read_message


def read_for(text: str, home: Currency) -> ParsedEntry | AmbiguousEntry:
    result = read_message(text)
    assert result is not None
    return apply_home_currency(result, home)


def test_plain_digits_take_a_rupiah_home() -> None:
    entry = read_for("makan 25000", Currency.IDR)
    assert isinstance(entry, ParsedEntry)
    assert (entry.amount_minor, entry.currency) == (25_000, Currency.IDR)


def test_plain_digits_take_a_yen_home() -> None:
    entry = read_for("makan 1200", Currency.JPY)
    assert isinstance(entry, ParsedEntry)
    assert (entry.amount_minor, entry.currency) == (1_200, Currency.JPY)


def test_a_yen_mark_wins_over_a_rupiah_home() -> None:
    assert read_for("ramen ¥1200", Currency.IDR).currency is Currency.JPY


def test_a_rupiah_mark_wins_over_a_yen_home() -> None:
    assert read_for("makan Rp25.000", Currency.JPY).currency is Currency.IDR


@pytest.mark.parametrize("text", ["makan 25.000 idr", "makan 25000 rp", "makan 25rb idr"])
def test_a_rupiah_mark_after_the_number_wins_over_a_yen_home(text: str) -> None:
    entry = read_for(text, Currency.JPY)
    assert isinstance(entry, ParsedEntry)
    assert (entry.currency, entry.description) == (Currency.IDR, "makan")


def test_a_rupiah_mark_before_the_next_number_is_that_numbers_mark() -> None:
    entry = read_for("beli 2 rp 15.000", Currency.JPY)
    assert isinstance(entry, ParsedEntry)
    assert (entry.amount_minor, entry.currency) == (15_000, Currency.IDR)
    assert read_for("rp 25.000 rp 30.000", Currency.JPY).currency is Currency.IDR


def test_implied_rupiah_stays_rupiah_for_a_yen_home_and_says_so() -> None:
    entry = read_for("makan 25rb", Currency.JPY)
    assert isinstance(entry, ParsedEntry)
    assert (entry.amount_minor, entry.currency, entry.is_currency_implied) == (
        25_000,
        Currency.IDR,
        True,
    )


def test_a_small_bare_number_is_a_yen_draft_for_a_yen_home() -> None:
    entry = read_for("kopi 500", Currency.JPY)
    assert isinstance(entry, ParsedEntry)
    assert (entry.amount_minor, entry.currency, entry.category) == (500, Currency.JPY, "Makan")


def test_a_small_bare_number_still_asks_for_a_rupiah_home() -> None:
    entry = read_for("kopi 500", Currency.IDR)
    assert isinstance(entry, AmbiguousEntry)
    assert entry.ambiguity == Ambiguous(AmbiguityReason.BELOW_MIN_UNITLESS, (500, 500_000))


def test_plain_digits_over_the_yen_limit_are_refused_for_a_yen_home() -> None:
    entry = read_for(f"bayar {MAX_ENTRY_YEN + 1}", Currency.JPY)
    assert isinstance(entry, AmbiguousEntry)
    assert entry.ambiguity == Ambiguous(AmbiguityReason.OVER_LIMIT)


def test_plain_digits_at_the_yen_limit_are_written_for_a_yen_home() -> None:
    entry = read_for(f"bayar {MAX_ENTRY_YEN}", Currency.JPY)
    assert isinstance(entry, ParsedEntry)


def test_choices_over_the_yen_limit_are_dropped_for_a_yen_home() -> None:
    entry = read_for("kopi 1500 roti 20000000", Currency.JPY)
    assert isinstance(entry, AmbiguousEntry)
    assert entry.ambiguity == Ambiguous(AmbiguityReason.SEVERAL_AMOUNTS, (1_500,))
    assert entry.currency is Currency.JPY


def test_several_bare_amounts_are_offered_as_written_for_a_yen_home() -> None:
    entry = read_for("kopi 500 roti 300", Currency.JPY)
    assert isinstance(entry, AmbiguousEntry)
    assert entry.ambiguity == Ambiguous(AmbiguityReason.SEVERAL_AMOUNTS, (500, 300))


def test_several_bare_amounts_still_offer_the_thousands_for_a_rupiah_home() -> None:
    entry = read_for("kopi 500 roti 300", Currency.IDR)
    assert isinstance(entry, AmbiguousEntry)
    assert 500_000 in entry.ambiguity.candidates


@pytest.mark.parametrize("text", ["makan 100 usd", "makan 20 sgd", "makan 50 cny", "makan ₩5000"])
def test_a_foreign_currency_is_still_refused_at_a_yen_home(text: str) -> None:
    entry = read_for(text, Currency.JPY)
    assert isinstance(entry, AmbiguousEntry)
    assert entry.ambiguity == Ambiguous(AmbiguityReason.FOREIGN_CURRENCY)


def test_a_rupiah_amount_beside_plain_digits_asks_the_currency_at_a_yen_home() -> None:
    entry = read_for("beli rp 50.000 1200", Currency.JPY)
    assert isinstance(entry, AmbiguousEntry)
    assert entry.ambiguity == Ambiguous(AmbiguityReason.UNCLEAR_CURRENCY)


def test_a_rupiah_amount_beside_plain_digits_stays_rupiah_at_a_rupiah_home() -> None:
    entry = read_for("beli rp 50.000 1200", Currency.IDR)
    assert isinstance(entry, AmbiguousEntry)
    assert entry.ambiguity.reason is AmbiguityReason.SEVERAL_AMOUNTS
    assert entry.currency is Currency.IDR


@pytest.mark.parametrize(
    ("currency", "limit"), [(Currency.IDR, 1_000_000_000), (Currency.JPY, 10_000_000)]
)
def test_each_currency_has_its_own_entry_limit(currency: Currency, limit: int) -> None:
    assert MAX_ENTRY_BY_CURRENCY[currency] == limit


@pytest.mark.parametrize(("text", "amount"), [("500", 500), ("1,200", 1_200), ("¥1200", 1_200)])
def test_a_correction_on_a_yen_draft_reads_yen_with_no_minimum(text: str, amount: int) -> None:
    assert parse_amount_in(text, Currency.JPY) == amount


@pytest.mark.parametrize("text", ["35rb", "Rp1200"])
def test_rupiah_written_as_a_correction_on_a_yen_draft_asks(text: str) -> None:
    assert parse_amount_in(text, Currency.JPY) == Ambiguous(AmbiguityReason.UNCLEAR_CURRENCY)


def test_a_correction_over_the_yen_limit_is_refused() -> None:
    too_much = str(MAX_ENTRY_YEN + 1)
    assert parse_amount_in(too_much, Currency.JPY) == Ambiguous(AmbiguityReason.OVER_LIMIT)


def test_a_correction_on_a_rupiah_draft_reads_rupiah_as_before() -> None:
    assert parse_amount_in("35rb", Currency.IDR) == 35_000


def test_a_yen_correction_on_a_rupiah_draft_is_refused() -> None:
    assert parse_amount_in("¥1200", Currency.IDR) == Ambiguous(AmbiguityReason.FOREIGN_CURRENCY)
