"""What a failed model call says about the provider, kept small enough to log and trace.

A provider's error body can quote the request, and so the person's words, so only two
things are read from it: the HTTP status code, and the provider's own error code or type
when it's a short machine word ("insufficient_quota", "rate_limit_exceeded"). Without the
status a 402 (out of credit), a 429 (rate limited) and a 500 looked the same: only the
exception's type was kept (Yosan 1.0's failed questions, 2026-12-26).
"""

import re
from dataclasses import dataclass
from typing import Final

from pydantic import BaseModel, ConfigDict, ValidationError
from pydantic_ai.exceptions import ModelHTTPError

# A machine word, never free text: letters, digits and . _ - only, as OpenAI-compatible
# providers write their codes. Anything else is left out rather than cut.
SHORT_CODE: Final = re.compile(r"[A-Za-z0-9_.-]{1,40}")


@dataclass(frozen=True)
class ProviderFailure:
    status_code: int
    error_code: str | None  # None: the body named no short code


class _ErrorFields(BaseModel):
    """The fields read from an error body: OpenAI's client passes the inner error object,
    other clients the whole body with the error under "error"."""

    model_config = ConfigDict(extra="ignore")
    code: object = None
    type: object = None
    error: "_ErrorFields | None" = None


def provider_failure(error: BaseException) -> ProviderFailure | None:
    """The provider's status and short code, from the first ModelHTTPError in the chain;
    None when no provider answered with an error (a timeout, a broken connection)."""
    cause: BaseException | None = error
    while cause is not None:
        if isinstance(cause, ModelHTTPError):
            return ProviderFailure(cause.status_code, _short_code(cause.body))
        cause = cause.__cause__ or cause.__context__
    return None


def _short_code(body: object) -> str | None:
    try:
        fields = _ErrorFields.model_validate(body)
    except ValidationError:
        return None  # not an object: a plain-text or empty body
    for value in (*_codes(fields.error), *_codes(fields)):
        if isinstance(value, str) and SHORT_CODE.fullmatch(value):
            return value
    return None


def _codes(fields: _ErrorFields | None) -> tuple[object, ...]:
    """The code first, then the type: the code is the more precise of the two."""
    return () if fields is None else (fields.code, fields.type)
