"""The JSON types for the plumbing every request shares, which carries results without
knowing their fields.

The gates, the recorded transaction (`ava.request.recorded`) and `api.shared.result_response` pass
each route's result on: they store it under its idempotency key, add its `request_id` or
pick its HTTP status. A route's own result type (a TypedDict or a Pydantic response model)
fits `JsonBody`. A TypedDict is accepted as a `Mapping[str, object]`, never as a
`dict[str, object]`, so the plumbing takes the Mapping.
"""

from collections.abc import Mapping

from pydantic import BaseModel

# A JSON object the plumbing built or read back. It knows no route's fields, so a reader
# checks the type of each field it uses.
type JsonObject = dict[str, object]

# A result handed over to be stored or sent: a plain dict, a TypedDict or a response model.
type JsonBody = Mapping[str, object] | BaseModel


def json_fields(body: JsonBody) -> Mapping[str, object]:
    """The body's fields as JSON would carry them: a response model is dumped in JSON mode,
    so its datetimes, Decimals and UUIDs become the strings the wire carries."""
    if isinstance(body, BaseModel):
        return body.model_dump(mode="json")
    return body
