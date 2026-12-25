"""T13 for numbers written the way people really type them: dotted, dashed, or in other scripts.

test_privacy.py holds the first T13 cases. These were found by the independent review:
a card or account number written with dots, or behind a leading zero, got past the
filter and into an entry's description.
"""

import time

import pytest

from ava.parsing.amount import MAX_TEXT_CHARS
from ava.parsing.message import AmbiguousEntry, ParsedEntry, parse_message
from ava.parsing.sensitive import hide_long_numbers, looks_sensitive

MAX_CHECK_SECONDS = 0.5  # Far above a normal check; only runaway backtracking gets near it.


@pytest.mark.parametrize(
    "message",
    [
        "makan 25rb kartu 0411.1111.1111.1111",
        "tf 50rb ke 0123.4567.8901.2345",
        "bayar 4111/1111/1111/1111",
        "bayar 4111_1111_1111_1111",
        "bayar 4111 1111.1111 1111",
        "bayar 500.000 4111 1111 1111 1111",
        "tf 50rb ke 0123:0456:0789:0123",
        "tf 50rb ke 0123|0456|0789|0123",
        "tf 50rb ke 0123*0456*0789*0123",
        "tf 50rb ke 0123~0456~0789~0123",
        "tf 50rb no 0123\u00b74567\u00b78901\u00b72345",
        "tf 50rb no 0123\u20224567\u20228901\u20222345",
        "tf 50rb no 0123\u30fb4567\u30fb8901\u30fb2345",
        "tf 50rb no 0123\u20094567\u20098901\u20092345",
        "tf 50rb no 0123\u30004567\u30008901\u30002345",
        "no 4.111.111.111.111.111 beli 50rb",
        "bayar 4111\u00a01111\u00a01111\u00a01111",
        "bayar 4111\u20131111\u20131111\u20131111",
        "bayar 4111\u200b1111\u200b1111\u200b1111",
        "bayar \uff14\uff11\uff11\uff11\uff11\uff11\uff11\uff11\uff11\uff11\uff11\uff11\uff11\uff11\uff11\uff11",
    ],
)
def test_a_card_number_with_any_separator_or_digits_is_caught(message: str) -> None:
    assert looks_sensitive(message)


@pytest.mark.parametrize(
    "message",
    [
        "bayar 50rb ke rek 0123.456.789",
        "tf 50rb rek 1234.567.890",
        "tf 50rb rek 012.345.678",
        "tf 50rb ke rek bri 0123-01-012345-50-1",
        "tf 50rb ke rek mandiri 123-00-1234567-8",
        "tf 50rb ke rek 0123 - 0456 - 0789",
        "tf 50rb ke rek 0123 . 0456 . 0789",
        "tf 50rb ke rek 0123..0456..0789",
        "beli 50rb no kartu 41111111",
    ],
)
def test_an_account_number_written_in_groups_is_caught(message: str) -> None:
    assert looks_sensitive(message)


@pytest.mark.parametrize(
    "message",
    [
        "tf 50rb pin 0123.45",
        "pin: 482913",
        "cvv 123",
        "PIN 0457",
        "tarik 500rb pin=0123",
        "tarik 500rb pin atm 0123",
        "tarik 500rb pin ke 0123",
        "tarik 500rb pinnya 0123",
        "beli 50rb cvv nya 012",
        "tarik 500rb pin atm bca saya 0123",
        "tf 50rb mpin 482913",
        "kode otp 482913",
        "kata sandi 482913",
        "password 4829",
    ],
)
def test_a_number_right_after_pin_or_cvv_is_caught(message: str) -> None:
    assert looks_sensitive(message)


@pytest.mark.parametrize(
    "message",
    [
        "125.000 250.000 300.000",
        "tf 15.000.000 ke rekening bca",
        "harga 1.500.000-2.000.000",
        "kos 1,200,000",
        "beli pin 150rb",
        "pinjam uang 500000",
        "tf ke rekening mandiri 1.500.000",
        "tf ke rekening ibu saya 12.500.000",
        "bayar kartu kredit 12.500.000",
        "tagihan kartu 12.500.000",
        "pin 25.000",
    ],
)
def test_amounts_in_thousands_groups_are_not_mistaken_for_a_number_to_hide(message: str) -> None:
    assert not looks_sensitive(message)


@pytest.mark.parametrize(
    ("message", "description"),
    [
        ("pulsa 08.1200.0000 50rb", "pulsa #"),
        ("pulsa 0812.0000 50rb", "pulsa #"),
        ("pulsa 0812-0000-0000 50rb", "pulsa #"),
        ("pulsa 0812 0000 0000 50rb", "pulsa #"),
        ("pulsa 0812 - 0000 - 0000 50rb", "pulsa #"),
        ("pulsa 0812:0000:0000 50rb", "pulsa #"),
        ("pulsa 0812 -- 0000 -- 0000 50rb", "pulsa # -- # -- #"),
        ("pulsa 0812 ... 0000 ... 0000 50rb", "pulsa # ... # ... #"),
        ("pulsa 0812 o 0000 o 0000 50rb", "pulsa # o # o #"),
        ("meja 25 pulsa 0812 o 0000 o 0000 50rb", "meja # pulsa # o # o #"),
    ],
)
def test_a_long_number_in_any_grouping_is_kept_out_of_the_description(
    message: str, description: str
) -> None:
    parsed = parse_message(message)
    assert isinstance(parsed, ParsedEntry)
    assert parsed.description == description


def test_digits_from_another_script_are_kept_out_of_the_description() -> None:
    parsed = parse_message("kopi \uff12\uff15 25rb")
    assert isinstance(parsed, AmbiguousEntry)
    assert parsed.description == "kopi #"


@pytest.mark.parametrize(
    "message",
    [
        "tf ke rek 123.456.789",
        "tf ke norek: 12.345.678",
        "rekening 1.234.567.890",
        "tf ke rek bca 123.456.789",
    ],
)
def test_a_grouped_number_right_after_an_account_word_is_caught(message: str) -> None:
    """It reads like an amount, so without this it would sit in a question as one (R7)."""
    assert looks_sensitive(message)


@pytest.mark.parametrize(
    "message",
    [
        "tf 50rb ke rek bca 1234 5678 90",
        "tf 50rb ke rek 123456 7890",
        "tf 50rb ke rekening 1234 5678",
        # 10 digits split 5-5 or 4-6, as BCA and BNI numbers are often written (bug 100).
        "rek bca 12345 67890",
        "tf ke rek bca 1234 567890",
        "tf ke rek bni 0123 456789",
        "rekening 98765 43210",
        "tf ke rek bca 12345 67890 500rb",
        # A year or a lone digit first, but the groups after it don't end like amounts.
        "tf ke rek bca 2001 234567",
        "norek 1998 765432",
        "rek 2001 2345678",
        "norek 2 0012 3456 7",
        "norek 7 0123 4567 8",
        "tf ke rek 3 4500 7812",  # one group ending in "00" isn't enough
    ],
)
def test_an_account_number_split_by_spaces_after_an_account_word_is_caught(message: str) -> None:
    assert looks_sensitive(message)


@pytest.mark.parametrize(
    "message", ["kopi 25rb roti 15rb", "tf ke rek 12345 500rb", "tf ke rekening 500 000"]
)
def test_spaced_numbers_short_of_an_account_number_are_not_refused(message: str) -> None:
    assert not looks_sensitive(message)


@pytest.mark.parametrize("message", ["rek 2024 350000", "tf ke rek bni 2024 1500000"])
def test_a_year_then_an_amount_after_an_account_word_is_not_an_account_number(message: str) -> None:
    """A year and one amount in hundreds; a year before more groups still counts as an account number."""
    assert not looks_sensitive(message)


def test_a_lone_digit_before_spaced_numbers_is_not_an_account_number() -> None:
    """A count or an item number before amounts in hundreds, not the start of an account."""
    assert not looks_sensitive("tf ke rek 3 4500 7800")


def test_a_year_before_more_than_one_group_is_still_an_account_number() -> None:
    assert looks_sensitive("rek bca 2024 5678 90")


def test_a_phone_number_in_groups_beside_a_bare_price_is_refused() -> None:
    """The groups join with the price into a card-length number. Safe: "50rb" goes through."""
    assert looks_sensitive("pulsa 0812 3456 7890 50000")
    assert not looks_sensitive("pulsa 0812 3456 7890 50rb")


def test_a_short_number_stays_in_the_description() -> None:
    parsed = parse_message("meja 25 makan 25rb")  # "tgl 25" would be the entry's date
    assert isinstance(parsed, ParsedEntry)
    assert parsed.description == "meja 25 makan"


@pytest.mark.parametrize(
    "filler",
    ["1.", "1 ", "1234 ", "123-", "\u00a01", "pin 1", "pin a ", "1.000 ", "1 - ", "0 . ", "1:"],
)
def test_a_long_run_of_digits_and_separators_is_checked_quickly(filler: str) -> None:
    message = (filler * MAX_TEXT_CHARS)[:MAX_TEXT_CHARS]
    started = time.perf_counter()
    looks_sensitive(message)
    hide_long_numbers(message)
    assert time.perf_counter() - started < MAX_CHECK_SECONDS


@pytest.mark.parametrize(
    "message",
    [
        "bayar rekening listrik 12 500 000",
        "rek listrik 2024 350000",
        "rekening air 3 450 000 00",
        "bayar rekening listrik 12.500.000",
        "bayar rekening PLN 12500000",
        "rekening telepon kantor 15.250.000",
    ],
)
def test_a_utility_bill_called_rekening_is_not_an_account_number(message: str) -> None:
    """ "Rekening listrik" is the electricity bill, so its amount is spending."""
    assert not looks_sensitive(message)


@pytest.mark.parametrize(
    "message", ["tf 50rb ke rek bca 1234 5678 90", "bayar listrik dari rekening 1234567890"]
)
def test_an_account_number_beside_a_bill_word_elsewhere_is_still_caught(message: str) -> None:
    assert looks_sensitive(message)


@pytest.mark.parametrize(
    "message",
    [
        "kopi 25rb kartu \u2074\u00b9\u00b9\u00b9 \u00b9\u00b9\u00b9\u00b9 \u00b9\u00b9\u00b9\u00b9 \u00b9\u00b9\u00b9\u00b9",
        "kopi 25rb \u2463" + "\u2460" * 15,
    ],
)
def test_a_card_number_in_superscript_or_circled_digits_is_caught(message: str) -> None:
    assert looks_sensitive(message)  # "⁴¹¹¹ ¹¹¹¹ …" and "④①①①…"


@pytest.mark.parametrize(
    "message",
    [
        "es teh \u00bd gelas 5rb",
        "kompres 39\u00b0 obat 25rb",
        "cat 20m\u00b2 350rb",
        "\u2460 kopi 25rb",
    ],
)
def test_halves_degrees_and_a_lone_superscript_or_circled_digit_are_not_refused(
    message: str,
) -> None:
    assert not looks_sensitive(message)
