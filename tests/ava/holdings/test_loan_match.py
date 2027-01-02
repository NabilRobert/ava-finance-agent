"""Which loan a spending entry's name means (D162, holdings/loan_match.py). Every name is
made up."""

import uuid
from datetime import date

import pytest

from ava.holdings.loan_match import loans_paid_by
from ava.holdings.worth import Holding
from ava.metadata.vocabulary import HoldingKind, HoldingSide
from ava.parsing.message import name_from, read_message


def _loan(name: str) -> Holding:
    return Holding(
        holding_id=uuid.uuid4(),
        side=HoldingSide.OWED,
        kind=HoldingKind.LOAN,
        name=name,
        unit="IDR",
        added_on=date(2026, 12, 1),
        closed_on=None,
        yearly_rate_bps=None,
        amounts=[(date(2026, 12, 1), 15_000_000)],
    )


def _paid(entry_name: str, *loan_names: str) -> list[str]:
    return [loan.name for loan in loans_paid_by(entry_name, [_loan(name) for name in loan_names])]


@pytest.mark.parametrize(
    ("entry_name", "loan_name"),
    [
        ("cicilan motor", "Motor"),
        ("cicilan motor", "Utang Motor"),
        ("nyicil motor", "motor"),
        ("motor dicicil", "motor"),
        ("utang ke budi", "Budi"),
        ("udah bayar cicilan motor tadi", "motor"),
        ("aku bayar cicilan motor", "motor"),
        ("cicilan motor bulan ini", "motor"),
        ("angsuran motor januari", "motor"),
        ("cicilan kulkas ke 3 dari 12", "kulkas"),
        ("cicilan motor ke-3", "motor"),
        ("cicilan motor 1/12", "motor"),
        ("cicilan motor 12x", "motor"),
        ("cicilan motornya", "motor"),
        ("cicilan motor beat", "Motor"),
        ("cicilan motor", "Motor Beat"),
        ("kpr", "KPR Rumah"),
        ("kpr rumah", "KPR"),
        ("paylater shopee", "Shopee Paylater"),
        ("kartu kredit", "Kartu Kredit BCA"),
        ("car loan", "car"),
        ("cicilan", "motor"),  # names no loan, so the only one is meant
        ("cicilan bulan ini", "motor"),
        ("utang", "Utang"),
        ("utang april", "Utang April"),  # a person, as no month is said
        ("utang januari", "Utang"),  # nobody's name
        ("januari bayar cicilan motor", "motor"),
        ("utang motor april", "motor"),
        ("utang bulan april", "motor"),
        ("cicilan april", "motor"),
        ("cicilan rumah", "KPR"),  # a KPR is a home's loan
        ("kpr", "Utang Rumah"),
    ],
)
def test_a_payment_finds_its_loan(entry_name: str, loan_name: str) -> None:
    assert _paid(entry_name, loan_name) == [loan_name]


@pytest.mark.parametrize(
    "entry_name",
    [
        "bensin motor",  # about the motorbike, not its loan
        "cicilan hp",
        "motor",
        "budi bayar utang motor",  # someone else pays
        "dibayar utang motor",
        "terima cicilan motor",
        "kasih utang motor",
        "bayarin cicilan motor adik",
        "kredit pulsa",
        "bunga pinjaman motor",  # interest and fees leave what is owed as it was
        "denda cicilan motor",
        "biaya admin cicilan motor",
        "sisa cicilan motor",  # says what is left
        "kpr",
        "paylater",
        "utang april",  # owed to someone called April
        "utang juli",
        "april bayar utang motor",
        "cicilan rumah sakit",  # a hospital's bill, about no house
    ],
)
def test_a_name_that_is_no_payment_of_the_loan_finds_none(entry_name: str) -> None:
    assert _paid(entry_name, "motor") == []


@pytest.mark.parametrize(
    "message",
    [
        "habis bayar cicilan motor 1jt",
        "abis bayar utang motor 1jt",
        "baru bayar cicilan motor 1jt",
        "akhirnya bayar utang motor 1jt",
        "alhamdulillah bayar cicilan motor 1jt",
        "tadi siang bayar utang motor 1jt",
        "malam ini bayar utang motor 1jt",
        "hari senin bayar cicilan motor 1jt",
        "finally paid motor loan 1jt",
    ],
)
def test_when_it_was_paid_is_nobody_else_paying(message: str) -> None:
    entry = read_message(message)
    assert entry is not None
    assert _paid(name_from(entry.description), "motor") == ["motor"]


def test_a_hospitals_bill_is_matched_by_its_own_name() -> None:
    assert _paid("cicilan rumah sakit", "Rumah", "Rumah Sakit") == ["Rumah Sakit"]


def test_the_same_name_beats_one_that_only_holds_it() -> None:
    assert _paid("cicilan motor beat", "Motor", "Motor Beat") == ["Motor Beat"]


def test_a_name_that_fits_two_loans_finds_both() -> None:
    assert _paid("cicilan motor", "Motor Beat", "Motor Vario") == ["Motor Beat", "Motor Vario"]


def test_a_payment_that_names_nothing_could_be_any_loan() -> None:
    assert _paid("cicilan", "motor", "KPR") == ["motor", "KPR"]


def test_a_loan_named_only_utang_is_not_found_by_another_name() -> None:
    assert _paid("cicilan motor", "Utang") == []
