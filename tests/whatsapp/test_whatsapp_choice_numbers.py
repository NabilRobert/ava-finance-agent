"""Reading a number typed to pick from a numbered list (choice_numbers.py): short decimal
numbers of any script, and nothing int() would refuse or a list could hold."""

import pytest

from whatsapp.choice_numbers import MAX_CHOICE_DIGITS, read_choice_number


@pytest.mark.parametrize(
    ("text", "number"),
    [("2", 2), ("12", 12), ("999", 999), ("\uff12", 2), ("\u0662", 2), ("007", 7)],
)
def test_a_short_decimal_number_of_any_script_is_read(text: str, number: int) -> None:
    assert read_choice_number(text) == number  # full-width and Arabic-Indic twos are 2


def test_a_number_longer_than_a_list_could_be_is_no_choice() -> None:
    assert read_choice_number("1" * (MAX_CHOICE_DIGITS + 1)) is None


def test_a_number_too_long_for_int_is_no_choice_not_a_crash() -> None:
    assert read_choice_number("9" * 4400) is None


@pytest.mark.parametrize("text", ["²", "①", "½"])
def test_a_digit_int_refuses_is_no_choice_not_a_crash(text: str) -> None:
    assert read_choice_number(text) is None  # "²" and "①" are digits to isdigit, not decimal


@pytest.mark.parametrize("text", ["", " 2", "2 ", "-2", "2.5", "dua"])
def test_anything_but_bare_decimal_digits_is_no_choice(text: str) -> None:
    assert read_choice_number(text) is None
