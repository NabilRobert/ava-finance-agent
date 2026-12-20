"""The JSON Yosan sends to the Google Sheets API.

A batchUpdate request nests Google's messages several levels deep, and the render code
merges looks and walks them for their field masks (render/cells.py: `mask`), so one
recursive alias types them rather than a TypedDict per Sheets message.
"""

from collections.abc import Mapping, Sequence
from typing import Any

# Any JSON value. Mapping and Sequence, not dict and list, so a dict built with narrower
# values (a GridRange of ints) still counts as JSON without being copied.
type JsonValue = str | int | float | bool | Sequence[JsonValue] | Mapping[str, JsonValue] | None

# A JSON object Yosan builds and may still add keys to (a look, a request).
type JsonObject = dict[str, JsonValue]

# One request of a spreadsheets.batchUpdate call, such as {"repeatCell": {...}}. Still Any
# inside: as a JsonObject it would break src/ava/sheet/connect.py (a list of its own dicts
# passed to batch_update), tests/sheet_fakes.py's FakeSheets (its batch_update takes
# list[dict[str, Any]]) and the tests that index deep into a request. Those are other
# areas' files, so the switch to JsonObject waits for them (wave 3).
type Request = dict[str, Any]
