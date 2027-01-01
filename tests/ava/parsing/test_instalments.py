"""Which word makes a loan message a payment, and which a debt (D162, bug 302): "cicilan motor
1,2jt" pays one month, "utang motor 15jt" is what is owed. Every message is made up."""

import pytest

from ava.metadata.vocabulary import HoldingKind, HoldingSide
from ava.parsing.holdings import HoldingRead, read_holding


@pytest.mark.parametrize(
    "message",
    [
        "cicilan motor 1,2jt",
        "nyicil motor 1,2jt",  # bug 302: was a motorbike owned, worth 1.200.000
        "angsuran motor 1,2jt",
        "motor dicicil 1,2jt",
        "installment motorbike 1,2jt",
    ],
)
def test_an_instalment_with_an_amount_is_a_payment_not_a_holding(message: str) -> None:
    assert read_holding(message) is None


@pytest.mark.parametrize(
    ("message", "amount"),
    [
        ("utang motor 15jt", 15_000_000),
        ("pinjaman motor 15jt", 15_000_000),
        ("sisa utang motor 13,8jt", 13_800_000),
        ("sisa cicilan motor 13,8jt", 13_800_000),
        ("sisa angsuran motor 13,8jt", 13_800_000),  # bug 302: was a motorbike owned
        ("sisa nyicil motor 13,8jt", 13_800_000),
        ("cicilan motor sisa 5jt", 5_000_000),
        ("utang cicilan motor 15jt", 15_000_000),
        ("aset cicilan motor 6,4jt", 6_400_000),  # the web's example of a debt
        ("punya cicilan motor 15jt", 15_000_000),
    ],
)
def test_a_debt_or_what_is_left_of_one_is_a_loan(message: str, amount: int) -> None:
    read = read_holding(message)
    assert isinstance(read, HoldingRead)
    assert (read.side, read.kind, read.amount_minor) == (
        HoldingSide.OWED,
        HoldingKind.LOAN,
        amount,
    )


@pytest.mark.parametrize(
    "message",
    [
        "utang apartemen 300jt",
        "sisa cicilan apartemen 300jt",
        "kpr rumah 300jt",
        "house loan 300jt",
    ],
)
def test_a_loan_for_a_home_is_a_debt_not_the_home(message: str) -> None:
    read = read_holding(message)
    assert isinstance(read, HoldingRead)
    assert (read.side, read.kind) == (HoldingSide.OWED, HoldingKind.LOAN)  # bug 302


def test_savings_meant_for_an_instalment_are_still_savings() -> None:
    read = read_holding("tabungan buat cicilan rumah 5jt")
    assert isinstance(read, HoldingRead) and read.kind == HoldingKind.SAVINGS


@pytest.mark.parametrize(
    ("kind_name", "side"),
    [
        ("Dana Cicilan", HoldingSide.OWNED),
        ("Angsuran", HoldingSide.OWED),
        ("Instalment", HoldingSide.OWED),
        ("Installment", HoldingSide.OWED),
    ],
)
def test_a_kind_the_person_named_after_an_instalment_is_still_their_kind(
    kind_name: str, side: HoldingSide
) -> None:
    read = read_holding(f"{kind_name} 5jt", own_kinds=((kind_name, side),))
    assert isinstance(read, HoldingRead) and read.custom_kind == kind_name
