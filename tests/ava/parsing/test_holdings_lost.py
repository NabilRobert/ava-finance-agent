"""Holdings the parser lost or drafted as spending (bugs 242, 246). Every message is made up."""

from ava.metadata.vocabulary import HoldingKind
from ava.parsing.holdings import HoldingRead, read_holding


def test_an_english_holding_in_millions_has_its_amount_and_a_clean_name() -> None:
    read = read_holding("I have 3 million in my Mandiri savings")  # bug 242
    assert isinstance(read, HoldingRead)
    assert (read.kind, read.amount_minor) == (HoldingKind.SAVINGS, 3_000_000)
    assert "million" not in read.name


def test_one_of_a_series_of_instalments_is_no_debt_held() -> None:
    assert read_holding("cicilan kulkas ke 3 dari 12, 400rb") is None  # bug 247


def test_an_instalment_without_a_series_place_is_still_a_debt() -> None:
    read = read_holding("cicilan motor 1jt")
    assert isinstance(read, HoldingRead) and read.kind == HoldingKind.LOAN
