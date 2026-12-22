"""A housing address is not a number plate (src/ava/parsing/identifiers.py: _has_plate).

"blok A 5 no 12" has the shape of a plate (a region letter, digits, letters), so a house's
everyday name or Keterangan was refused as holding a plate.
"""

import pytest

from ava.parsing.identifiers import holding_text_is_sensitive

ADDRESSES = (
    "Rumah di perumahan Griya blok A 5 no 12",
    "Rumah blok B 12 rt 3",
    "Rumah tipe 36 blok F 2 no 9",
    "Ruko blok D 10 lt 2",
    "Apartemen tower B 12 ab",
    "Tanah kav. D 12 AB",
)
PLATES = (
    "Avanza B 1234 XYZ",
    "motor D 4567 AB",
    "mobil blok M, plat B 1234 NO",
    "plat no B 1234 XYZ",
    "nomor polisi D 4567 AB",
)


@pytest.mark.parametrize("address", ADDRESSES)
def test_a_housing_address_is_not_read_as_a_plate(address: str) -> None:
    assert not holding_text_is_sensitive(address)


@pytest.mark.parametrize("plate", PLATES)
def test_a_plate_is_still_refused(plate: str) -> None:
    assert holding_text_is_sensitive(plate)
