"""Reading WAHA's answer to "which LID holds this number now?" (bug 125, bug hunt 118).

`GET /api/{session}/lids/pn/{phone}` answers `{"lid": "...@lid", "pn": "...@c.us"}`, 404 or
`{"lid": null}` when WAHA knows no LID for the number. The startup re-key (the WhatsApp
service) and `ava whatsapp-rekey-numbers` both read the answer here, so a dry run counts
what a startup run does, and nothing that isn't a LID Ava accepts is ever keyed on.
"""

import re
from typing import Final

import httpx
from pydantic import BaseModel, ValidationError

HTTP_NOT_FOUND: Final = 404  # WAHA's answer for a number it pairs with no LID
# What Ava accepts as a LID (api/whatsapp.py's WhatsAppId, the LID half): checked here too,
# so one odd answer is one failed lookup, never a refused request for every row.
LID_PATTERN: Final = re.compile(r"^[0-9A-Za-z._:-]{1,50}@lid$")


class UnreadableLookupError(Exception):
    """WAHA answered, but not with a LID or "none": counted as a failed lookup."""


class _Pairing(BaseModel):
    lid: str | None = None  # None: WAHA knows no LID for the number


def is_lid(value: str) -> bool:
    return LID_PATTERN.fullmatch(value) is not None


def lid_from_answer(status_code: int, body: bytes) -> str | None:
    """The LID WAHA names, or None when it names none. Raises UnreadableLookupError for any
    other answer: an error status, a body that isn't a pairing, or a LID Ava would refuse."""
    if status_code == HTTP_NOT_FOUND:
        return None
    if not httpx.codes.is_success(status_code):
        raise UnreadableLookupError(f"status {status_code}")
    try:
        lid = _Pairing.model_validate_json(body).lid
    except ValidationError:
        raise UnreadableLookupError("not a pairing") from None
    if not lid:
        return None
    if not is_lid(lid):
        raise UnreadableLookupError("not a LID")
    return lid
