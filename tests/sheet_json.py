"""Typed reads of the JSON the sheet code builds for Google, for the tests and fakes that look
deep into a batchUpdate request.

A request is a SheetsJson (src/ava/sheet/google_json.py): every value inside it is any JSON
value, so pyright can't tell an object from a list or a number. Each helper checks the value
with isinstance at every step, so a request of the wrong shape fails the test with a message
saying what was there, instead of slipping through as an unchecked value.
"""

from collections.abc import Mapping, Sequence
from typing import TypedDict

from ava.sheet.google_json import JsonValue


class CellValue(TypedDict, total=False):
    """A cell's userEnteredValue as the renderer writes it: one of these keys."""

    stringValue: str
    numberValue: int | float
    formulaValue: str


# One step into nested JSON: a key into an object, or a position in a list.
type Step = str | int


def object_of(value: JsonValue) -> Mapping[str, JsonValue]:
    """The value as a JSON object; anything else fails the test."""
    if not isinstance(value, Mapping):
        raise TypeError(f"expected a JSON object, found {value!r}")
    return value


def items_of(value: JsonValue) -> Sequence[JsonValue]:
    """The value as a JSON list; anything else, text included, fails the test."""
    if isinstance(value, str) or not isinstance(value, Sequence):
        raise TypeError(f"expected a JSON list, found {value!r}")
    return value


def value_at(value: JsonValue, *path: Step) -> JsonValue:
    """The value reached by following the path. A missing key or position raises KeyError
    or IndexError, as plain indexing would."""
    found = value
    for step in path:
        if isinstance(step, str):
            found = object_of(found)[step]
        else:
            found = items_of(found)[step]
    return found


def object_at(value: JsonValue, *path: Step) -> Mapping[str, JsonValue]:
    """The JSON object reached by following the path."""
    return object_of(value_at(value, *path))


def items_at(value: JsonValue, *path: Step) -> Sequence[JsonValue]:
    """The JSON list reached by following the path."""
    return items_of(value_at(value, *path))


def text_at(value: JsonValue, *path: Step) -> str:
    """The text reached by following the path."""
    found = value_at(value, *path)
    if not isinstance(found, str):
        raise TypeError(f"expected text at {path!r}, found {found!r}")
    return found


def int_at(value: JsonValue, *path: Step) -> int:
    """The whole number reached by following the path."""
    found = value_at(value, *path)
    if not isinstance(found, int):
        raise TypeError(f"expected a whole number at {path!r}, found {found!r}")
    return found


def object_or_empty(value: JsonValue, *keys: str) -> Mapping[str, JsonValue]:
    """The object reached by following the keys, or an empty one as soon as a key is
    missing: `.get(key, {})` at each step."""
    found = object_of(value)
    for key in keys:
        if key not in found:
            return {}
        found = object_of(found[key])
    return found


def items_or_empty(value: JsonValue, *keys: str) -> Sequence[JsonValue]:
    """The list under the last key, or an empty one as soon as a key is missing:
    `.get(key, {})` at each step, then `.get(last_key, [])`."""
    *outer_keys, last_key = keys
    fields = object_or_empty(value, *outer_keys)
    if last_key not in fields:
        return []
    return items_of(fields[last_key])


def cell_value_of(written: JsonValue) -> CellValue:
    """A written userEnteredValue as a CellValue. A key the renderer doesn't write fails the
    test rather than being dropped."""
    fields = object_of(written)
    unknown = set(fields) - CellValue.__optional_keys__
    assert not unknown, f"unexpected keys {unknown} in {fields}"
    value = CellValue()
    if "stringValue" in fields:
        value["stringValue"] = text_at(fields, "stringValue")
    if "formulaValue" in fields:
        value["formulaValue"] = text_at(fields, "formulaValue")
    if "numberValue" in fields:
        number = fields["numberValue"]
        assert isinstance(number, int | float), f"not a number: {number!r}"
        value["numberValue"] = number
    return value
