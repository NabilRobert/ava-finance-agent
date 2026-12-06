"""apply_home_currency as a specification (D39): what plain digits become for each home."""

import pytest

from ava.parsing.amount import MAX_ENTRY_YEN, AmbiguityReason, Ambiguous, Currency
from ava.parsing.home_currency import MAX_ENTRY_BY_CURRENCY, apply_home_currency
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


@pytest.mark.parametrize(
    ("currency", "limit"), [(Currency.IDR, 1_000_000_000), (Currency.JPY, 10_000_000)]
)
def test_each_currency_has_its_own_entry_limit(currency: Currency, limit: int) -> None:
    assert MAX_ENTRY_BY_CURRENCY[currency] == limit
