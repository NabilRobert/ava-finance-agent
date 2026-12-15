"""The amount a holding message is read as (src/ava/parsing/holdings.py): the money in it,
not another number written beside it, in the unit the message gives."""

import pytest

from ava.parsing.holdings import HoldingRead, read_holding


def _amount(text: str) -> int | None:
    read = read_holding(text, "IDR")
    assert isinstance(read, HoldingRead), read
    return read.amount_minor


@pytest.mark.parametrize(
    ("message", "amount"),
    [
        ("mobil 2019 150jt", 150_000_000),
        ("tabungan 2025 5jt", 5_000_000),
    ],
)
def test_an_amount_with_a_money_unit_wins_over_a_bare_number(message: str, amount: int) -> None:
    assert _amount(message) == amount


@pytest.mark.parametrize(
    ("message", "amount"),
    [
        ("tanah 300 m2 di bogor 1,5m", 1_500_000_000),
        ("tanah 300m² 1,5m", 1_500_000_000),
        ("tanah 300 m2", None),
    ],
)
def test_an_area_in_square_metres_is_never_read_as_money(message: str, amount: int | None) -> None:
    assert _amount(message) == amount


@pytest.mark.parametrize(
    ("message", "cents"),
    [
        ("punya 2 juta dolar", 200_000_000),
        ("aset dolar 1,5jt", 150_000_000),
        ("dolar 5rb", 500_000),
        ("120,50 dolar", 12_050),
    ],
)
def test_a_foreign_amount_keeps_its_juta_or_ribu(message: str, cents: int) -> None:
    assert _amount(message) == cents


@pytest.mark.parametrize(
    ("message", "milligrams"),
    [
        ("emas 1.234.567 gram", 1_234_567_000),
        ("perak 1.234,5 gram", 1_234_500),
        ("emas 1,5 gram", 1_500),
    ],
)
def test_grams_keep_every_digit_of_a_grouped_number(message: str, milligrams: int) -> None:
    assert _amount(message) == milligrams


@pytest.mark.parametrize(
    ("message", "amount"),
    [
        ("rumah 1,5 miliar", 1_500_000_000),
        ("tabungan 2 miliar", 2_000_000_000),
        ("aset rp 2.000.000.000", 2_000_000_000),
        ("rumah 1500m", 1_500_000_000_000),
        ("rumah 1,5m", 1_500_000_000),
        ("aset tabungan ¥50.000.000", 50_000_000),
    ],
)
def test_a_holding_is_not_held_to_an_entrys_cap(message: str, amount: int) -> None:
    assert _amount(message) == amount


@pytest.mark.parametrize("message", ["rumah 10.000.000.000 miliar", "rumah 10.000.000.000m"])
def test_a_holding_past_the_columns_limit_is_asked_for(message: str) -> None:
    assert _amount(message) is None


@pytest.mark.parametrize("message", ["aset dolar 1,5m", "punya 2m dolar"])
def test_a_foreign_amount_in_m_is_asked_for(message: str) -> None:
    """Million in English, miliar in Indonesian: only a house's "m" is sure (miliar)."""
    assert _amount(message) is None


@pytest.mark.parametrize(
    ("message", "cents"),
    [
        ("punya dolar 2 jt 500rb", 250_000_000),
        ("aset dolar 2jt500", 250_000_000),
        ("aset yen 2 juta 500 ribu", 2_500_000),
    ],
)
def test_a_foreign_amount_in_two_parts_is_read_whole(message: str, cents: int) -> None:
    assert _amount(message) == cents


def test_a_foreign_amount_with_a_lower_part_too_big_is_asked_for() -> None:
    assert _amount("punya dolar 2 jt 1500rb") is None


@pytest.mark.parametrize(
    "message", ["emas 1e400 gram", "emas 1e3 gram", "dolar 1e3", "aset dolar 2,5e3", "aset 1e3"]
)
def test_a_number_in_scientific_notation_is_asked_for(message: str) -> None:
    """The entry reader never reads "1e3" as an amount ("kopi 1e3" has none), nor does this."""
    assert _amount(message) is None
