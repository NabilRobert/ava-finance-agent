"""The JSON Yosan sends to the Google Sheets API and the parts of Google's answers it reads.

A batchUpdate request nests Google's messages several levels deep, and the render code
merges looks and walks them for their field masks (render/cells.py: `mask`), so one
recursive alias types them rather than a TypedDict per Sheets message. Google's answers,
and the service account's key file, are TypedDicts listing only the fields Yosan reads
(src/ava/sheet/google.py).
"""

from collections.abc import Mapping, Sequence
from typing import Any, NotRequired, TypedDict

# Any JSON value. Mapping and Sequence, not dict and list, so a dict built with narrower
# values (a GridRange of ints) still counts as JSON without being copied.
type JsonValue = str | int | float | bool | Sequence[JsonValue] | Mapping[str, JsonValue] | None

# A JSON object Yosan builds for Google and may still add keys to (a look, a request). Not
# ava.json_types.JsonObject: its values are JSON all the way down, since Google's messages nest.
type SheetsJson = dict[str, JsonValue]

# One request of a spreadsheets.batchUpdate call, such as {"repeatCell": {...}}. Still Any
# inside: as a SheetsJson it would break src/ava/sheet/connect.py (a list of its own dicts
# passed to batch_update), tests/sheet_fakes.py's FakeSheets (its batch_update takes
# list[dict[str, Any]]) and the tests that index deep into a request. Those are other
# areas' files, so the switch to SheetsJson waits for them (wave 3).
type Request = dict[str, Any]


class TabProperties(TypedDict):
    """A tab's SheetProperties: the fields Yosan asks for. Google spells them in camelCase."""

    sheetId: int
    title: str
    index: int


class TabJson(TypedDict):
    """One tab in a spreadsheets.get answer."""

    properties: TabProperties


class SpreadsheetProperties(TypedDict):
    """The spreadsheet's own properties: Yosan asks only for the locale."""

    locale: str


class SpreadsheetJson(TypedDict):
    """A spreadsheets.get answer, cut down by Yosan's `fields` mask."""

    properties: SpreadsheetProperties
    sheets: NotRequired[list[TabJson]]  # read with a default: Google leaves out empty fields


class ValueRangeJson(TypedDict):
    """A spreadsheets.values.get answer."""

    values: NotRequired[list[list[object]]]  # left out when every cell in the range is empty


class ServiceAccountKey(TypedDict):
    """Google's service-account JSON key: the fields Yosan reads. The dict keeps every other
    field of the file too, since google-auth's signer reads `private_key_id` from it."""

    private_key: str
    client_email: str  # the address people share their sheet with
    token_uri: str  # where the signed JWT is traded for an access token
