"""Reading WAHA's JSON, whose shape Yosan doesn't control (D72). waha.py takes each webhook
event and API answer as `object` and narrows it here before reading a field.

A value of the wrong kind raises TypeError, as indexing it would have, so a signed event
this code can't read still ends as MalformedEventError and an odd API answer still fails.
"""

from datetime import UTC, datetime
from typing import cast

# A JSON object's fields; their values are any JSON, checked where they're read.
type JsonObject = dict[str, object]


def json_object(value: object) -> JsonObject:
    """The fields of a JSON object; TypeError for anything else (a list, text, null)."""
    if not isinstance(value, dict):
        raise TypeError(type(value).__name__)
    # isinstance can only say dict, not its key type; a parsed JSON object's keys are text.
    return cast("JsonObject", value)


def fields_or_empty(value: object) -> JsonObject:
    """A JSON object's fields, or none when it's something else (null, a list)."""
    try:
        return json_object(value)
    except TypeError:
        return {}


def timestamp_of(value: object) -> datetime:
    """A WAHA timestamp (seconds since 1970, as a number or text) as a UTC time. Anything
    else raises TypeError, an impossible number ValueError or OverflowError, as int() would."""
    if not isinstance(value, int | float | str):
        raise TypeError(type(value).__name__)
    return datetime.fromtimestamp(int(value), tz=UTC)
