"""Reading a typed phone number into E.164 (D153). Every number here is made up."""

import pytest

from ava.people.phone_numbers import is_only_digits, read_number


@pytest.mark.parametrize(
    "typed",
    [
        "081200000001",
        "0812-0000-0001",
        "+62 812 0000 0001",
        "62812 0000 0001",
        "(0812) 0000.0001",
        "+62 (0)812-0000-0001",  # the 0 stays home when the country code is there
        "0062 812 0000 0001",
        "0812\u20110000\u20130001",  # the dashes a phone's keyboard makes
        "\uff10\uff18\uff11\uff12\uff10\uff10\uff10\uff10\uff10\uff10\uff10\uff11",  # full width
        "  0812 0000 0001. ",
    ],
)
def test_every_way_to_write_one_indonesian_number_is_kept_the_same(typed: str) -> None:
    assert read_number(typed) == ("+6281200000001", None)


@pytest.mark.parametrize(
    ("typed", "kept"),
    [
        ("+44 7700 900123", "+447700900123"),
        ("+1 (202) 555-0123", "+12025550123"),
        ("0081 90-0000-0000", "+819000000000"),
    ],
)
def test_a_foreign_number_needs_its_country_code(typed: str, kept: str) -> None:
    assert read_number(typed) == (kept, None)


@pytest.mark.parametrize(
    ("typed", "problem"),
    [
        ("", "not_a_number"),
        ("+", "not_a_number"),
        ("nomorku 0812", "not_a_number"),
        ("0812+0000", "not_a_number"),
        ("0812 0000 0001 ext 2", "not_a_number"),
        ("\u0660\u0668\u0661\u0662\u0660\u0660\u0660\u0660", "not_a_number"),  # other digits
        ("812 0000 0001", "no_country"),
        ("+0812 0000 0001", "no_country"),
        ("000 812 0000 0001", "no_country"),
    ],
)
def test_what_is_no_number_says_why(typed: str, problem: str) -> None:
    assert read_number(typed) == (None, problem)


def test_the_length_counts_the_country_code() -> None:
    shortest, longest = "+62" + "1" * 7, "+62" + "1" * 13
    assert read_number(shortest) == (shortest, None)
    assert read_number(longest) == (longest, None)
    assert read_number(shortest[:-1]) == (None, "too_short")
    assert read_number(longest + "1") == (None, "too_long")


@pytest.mark.parametrize(
    ("typed", "is_one"),
    [("0812-0000-0001", True), ("+62 812", True), ("812", True), ("kopi 20", False), ("", False)],
)
def test_a_message_of_digits_alone_is_told_from_an_entry(typed: str, is_one: bool) -> None:
    assert is_only_digits(typed) == is_one
