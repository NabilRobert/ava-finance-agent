"""Holdings written in Japanese and Arabic: a person's own kind is found however wide its
letters were typed, as its name is saved read as it looks (category_names.py: tidy_name)."""

import pytest

from ava.category_names import tidy_name
from ava.metadata.vocabulary import HoldingSide
from ava.parsing.holdings import HoldingRead, read_holding


def _read(text: str, own_name: str | None = None) -> HoldingRead:
    own = () if own_name is None else ((tidy_name(own_name), HoldingSide.OWNED),)
    read = read_holding(text, "IDR", own)
    assert isinstance(read, HoldingRead), read
    return read


@pytest.mark.parametrize(
    ("named", "message"),
    [
        ("ｶﾌｪ", "aset ｶﾌｪ 5jt"),  # half-width katakana, saved full-width
        ("カフェ", "aset ｶﾌｪ 5jt"),
        ("ｶﾌｪ", "aset カフェ 5jt"),
        ("\uff4b\uff4f\uff50\uff49", "aset \uff4b\uff4f\uff50\uff49 5jt"),  # full-width "kopi"
        ("كتاب", "aset ﻛﺘﺎﺏ 5jt"),  # Arabic presentation forms
    ],
)
def test_an_own_kind_is_found_however_wide_it_was_typed(named: str, message: str) -> None:
    read = _read(message, named)
    assert (read.custom_kind, read.amount_minor) == (tidy_name(named), 5_000_000)
