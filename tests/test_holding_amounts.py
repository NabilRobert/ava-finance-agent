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
