"""Reading WAHA's JSON, whose shape Yosan doesn't control (D72). waha.py takes each webhook
event and API answer as `object` and narrows it here (a JSON object with ava_client's
`json_object`, shared with the bot's cards) before reading a field.

A value of the wrong kind raises TypeError, as indexing it would have, so a signed event
this code can't read still ends as MalformedEventError and an odd API answer still fails.
"""

from datetime import UTC, datetime

from ava_client import JsonObject, json_object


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
