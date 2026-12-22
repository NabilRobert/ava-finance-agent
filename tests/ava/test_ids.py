from datetime import timedelta

from ava.ids import uuid7
from tests.support.factories import T0


def test_uuid7_has_version_7_and_the_rfc_variant() -> None:
    value = uuid7(T0)
    assert value.version == 7
    assert value.variant == "specified in RFC 4122"


def test_uuid7_sorts_by_time() -> None:
    earlier, later = uuid7(T0), uuid7(T0 + timedelta(milliseconds=1))
    assert earlier < later


def test_uuid7_with_the_same_random_bits_is_repeatable() -> None:
    assert uuid7(T0, random_bits=12345) == uuid7(T0, random_bits=12345)
