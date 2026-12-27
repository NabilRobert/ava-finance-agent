"""A person's own kinds read as holding words (D61): their name makes a message a holding
and picks the kind and side; the longest word wins, and a tie goes to the person's own."""

import pytest

from ava.metadata.vocabulary import HoldingKind, HoldingSide
from ava.parsing.holdings import HoldingRead, read_holding

SAHAM = ("Saham", HoldingSide.OWNED)
DEPOSITO = ("Deposito", HoldingSide.OWNED)
KARTU_KREDIT = ("Kartu Kredit", HoldingSide.OWED)


def _read(text: str, *own: tuple[str, HoldingSide]) -> HoldingRead:
    read = read_holding(text, "IDR", own)
    assert isinstance(read, HoldingRead), read
    return read


def test_a_custom_kinds_name_makes_the_message_a_holding_of_it() -> None:
    read = _read("saham bbca 10jt", SAHAM)
    assert (read.kind, read.custom_kind, read.unit, read.amount_minor) == (
        HoldingKind.OTHER,
        "Saham",
        "IDR",
        10_000_000,
    )


def test_a_custom_kind_of_what_is_owed_makes_an_owed_holding() -> None:
    read = _read("kartu kredit bca 3jt", KARTU_KREDIT)
    assert (read.side, read.custom_kind) == (HoldingSide.OWED, "Kartu Kredit")


def test_a_custom_name_as_long_as_a_fixed_word_beats_it() -> None:
    assert _read("deposito bca 50jt", DEPOSITO).custom_kind == "Deposito"


def test_a_longer_fixed_word_beats_a_shorter_custom_name() -> None:
    read = _read("tabungan emas saham 10 gram", SAHAM)
    assert (read.kind, read.custom_kind) == (HoldingKind.GOLD, None)


def test_a_custom_name_inside_another_word_is_not_found() -> None:
    assert read_holding("sahamnya naik 10jt", "IDR", (SAHAM,)) is None


def test_without_custom_kinds_the_reader_is_unchanged() -> None:
    assert _read("deposito bca 50jt").kind == HoldingKind.SAVINGS


def test_a_custom_name_with_a_letter_casefold_changes_is_found() -> None:
    # "ß".casefold() is "ss", but a message is only lower-cased: "straße" stays as typed.
    assert _read("straße 10jt", ("Straße", HoldingSide.OWNED)).custom_kind == "Straße"


def test_a_custom_name_of_only_invisible_characters_is_never_found() -> None:
    assert read_holding("saham 10jt", "IDR", (("​", HoldingSide.OWNED),)) is None


def test_digits_in_a_custom_name_are_not_read_as_the_amount() -> None:
    read = _read("kopi 35rb 10jt", ("Kopi 35rb", HoldingSide.OWNED))
    assert (read.custom_kind, read.amount_minor) == ("Kopi 35rb", 10_000_000)


def test_an_own_kind_named_like_a_spending_word_leaves_the_message_spending() -> None:
    # K9b: a person's own kind "Kopi" mustn't turn their coffee into an asset.
    assert read_holding("kopi 25rb", "IDR", (("Kopi", HoldingSide.OWNED),)) is None


def test_aset_first_still_makes_a_spending_named_own_kind_a_holding() -> None:
    read = _read("aset kopi luwak 25jt", ("Kopi", HoldingSide.OWNED))
    assert (read.custom_kind, read.amount_minor) == ("Kopi", 25_000_000)


@pytest.mark.parametrize(
    "name", ["Jam tangan", "Sepeda", "Gitar", "Mainan", "Lego", "Arisan", "Camera", "時計"]
)
def test_an_own_kind_named_like_a_category_phrase_is_still_read_as_a_holding(name: str) -> None:
    """The category lists name these things too, but only the short list of spending words
    makes a person's own kind spending (bug 153)."""
    read = _read(f"{name.lower()} 5jt", (name, HoldingSide.OWNED))
    assert (read.custom_kind, read.amount_minor) == (name, 5_000_000)
