"""Entries the parser lost or put on the wrong side (bugs 237-247): each now drafts as what
it is, or asks. Every message is made up."""

import pytest

from ava.parsing.amount import AmbiguityReason
from ava.parsing.message import AmbiguousEntry, Direction, ParsedEntry, read_message


def _entry(message: str) -> ParsedEntry:
    entry = read_message(message)
    assert isinstance(entry, ParsedEntry)
    return entry


@pytest.mark.parametrize(
    ("message", "amount"),
    [("sarapan di rm sederhana 32.000", 32_000), ("makan siang rm padang 25rb", 25_000)],
)
def test_rm_away_from_a_number_is_a_restaurant(message: str, amount: int) -> None:
    assert _entry(message).amount_minor == amount  # rumah makan, not ringgit (bug 237)


@pytest.mark.parametrize("message", ["beli kopi 15 rm", "rm 50 buat oleh2"])
def test_rm_beside_a_number_is_still_ringgit(message: str) -> None:
    entry = read_message(message)
    assert isinstance(entry, AmbiguousEntry)
    assert entry.ambiguity.reason == AmbiguityReason.FOREIGN_CURRENCY


@pytest.mark.parametrize(
    ("message", "amount"),
    [
        ("kirim adek 500rb tiap tgl 10, udah tadi", 500_000),
        ("bayar kos 1jt tiap tanggal 5", 1_000_000),
    ],
)
def test_tiap_before_a_date_says_how_often_not_when(message: str, amount: int) -> None:
    entry = _entry(message)  # no price per item, and not dated the 10th (bug 239)
    assert (entry.amount_minor, entry.said_date) == (amount, None)


def test_a_date_without_tiap_is_still_the_entrys_date() -> None:
    said_date = _entry("bayar kos 1jt tgl 5").said_date
    assert said_date is not None and said_date.day == 5


@pytest.mark.parametrize(
    ("message", "amount"),
    [("paid tuition 1.8 million for the semester", 1_800_000), ("rent 2.5 million", 2_500_000)],
)
def test_million_in_english_is_juta(message: str, amount: int) -> None:
    assert _entry(message).amount_minor == amount  # bug 240


@pytest.mark.parametrize(
    "message", ["got 200k from selling my old desk", "sold my bike 1.5 million"]
)
def test_money_from_selling_in_english_is_income(message: str) -> None:
    assert _entry(message).direction == Direction.INCOME  # bug 245


@pytest.mark.parametrize("message", ["selling fee shopee 5k", "sell my desk 200k"])
def test_a_selling_fee_or_a_sale_not_yet_made_stays_spending(message: str) -> None:
    assert _entry(message).direction == Direction.SPENDING


@pytest.mark.parametrize(
    ("message", "amount"),
    [("pulsa 50rb dapet 10 gb", 50_000), ("paket data 100rb dapet 25gb", 100_000)],
)
def test_dapet_before_a_count_is_what_came_with_the_purchase(message: str, amount: int) -> None:
    entry = _entry(message)  # 10 gb is no money and no income (bug 243)
    assert (entry.amount_minor, entry.direction) == (amount, Direction.SPENDING)


def test_dapet_before_money_is_still_income() -> None:
    assert _entry("dapet 50rb dari ibu").direction == Direction.INCOME


@pytest.mark.parametrize(
    ("message", "amount"),
    [
        ("risol 4 biji @3rb total 12rb", 12_000),
        ("cuci jas 2 potong 25rb/potong jadi 50rb", 50_000),
    ],
)
def test_a_total_that_a_count_times_the_price_each_makes_wins(message: str, amount: int) -> None:
    entry = _entry(message)  # bug 238
    assert (entry.amount_minor, entry.currency) == (amount, "IDR")  # a StrEnum equals its value


@pytest.mark.parametrize(
    "message",
    [
        "kopi 2 @25rb total 60rb",
        "kopi @25rb total 50rb",
        "kopi 2 @25rb bayar 50rb",
    ],  # no total word
)
def test_a_total_that_doesnt_fit_the_price_each_is_asked_about(message: str) -> None:
    entry = read_message(message)
    assert isinstance(entry, AmbiguousEntry)
    assert entry.ambiguity.reason == AmbiguityReason.PER_ITEM_PRICE


def test_one_of_a_series_is_no_money_and_the_payment_is_spending() -> None:
    entry = _entry("cicilan kulkas ke 3 dari 12, 400rb")  # bug 247
    assert (entry.amount_minor, entry.direction) == (400_000, Direction.SPENDING)


def test_a_count_of_days_is_no_amount() -> None:
    assert read_message("besok genap 100 harinya") is None  # bug 247


def test_foreign_digits_with_no_amount_are_still_asked_about() -> None:
    entry = read_message("097r\u00b2b,")
    assert isinstance(entry, AmbiguousEntry)
    assert entry.ambiguity.reason == AmbiguityReason.FOREIGN_DIGITS


@pytest.mark.parametrize(
    "message",
    [
        "dapet 2 minggu kerja 500rb",
        "dapet 3 hari jaga toko 300rb",
        "dapat 2 jam ngajar 200rb",
        "dapet 5 orang arisan 1jt",
        "dapet 2 bulan komisi 3jt",
        "komisi 1jt dapet 2 bulan",  # a span is paid for, never what came with a purchase
        "jaga toko 300rb dapet 3 hari",  # a span, though "toko" names a shop
        "ngajar 200rb dapet 2 liter minyak",  # nothing bought before the price
        "beras 50rb dapet 5 kg",  # a quantity but no data size: may be wages in kind
        "jaga toko 50rb dapet 5 kg",
    ],
)
def test_dapet_beside_money_received_stays_income(message: str) -> None:
    assert _entry(message).direction == Direction.INCOME  # bug 243: the price comes after


def test_sold_out_is_no_money_in() -> None:
    assert _entry("sold out sepatu 300k").direction == Direction.SPENDING  # bug 245
