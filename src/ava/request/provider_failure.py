"""What a failed model call says about the provider, kept small enough to log and trace.

A provider's error body can quote the request, and so the person's words, so only two
things are read from it: the HTTP status code, and the provider's own error code or type
when it's a short machine word ("insufficient_quota", "rate_limit_exceeded"). Without the
status a 402 (out of credit), a 429 (rate limited) and a 500 looked the same: only the
exception's type was kept (Yosan 1.0's failed questions, 2026-12-26).

`failure_kind` sorts a failure for what Ask does next (D115): a transient one is tried once
more, an out-of-credit one gets its own reply and tells the admin, anything else gets the
usual "try again later".
"""

import re
from dataclasses import dataclass
from typing import Final, Literal

from pydantic import BaseModel, ConfigDict, ValidationError
from pydantic_ai.exceptions import ModelHTTPError

# A machine word, never free text: letters, digits and . _ - only, as OpenAI-compatible
# providers write their codes. Anything else is left out rather than cut.
SHORT_CODE: Final = re.compile(r"[A-Za-z0-9_.-]{1,40}")
OUT_OF_CREDIT_STATUS: Final = 402  # Payment Required
CLIENT_ERRORS: Final = range(400, 500)  # HTTP's 4xx: the request was refused as sent
# Busy or briefly broken: worth one more try (D115).
TRANSIENT_STATUSES: Final = frozenset({429, 500, 502, 503, 504})
# Codes that mean the account's money ran out, matched whole: OpenAI's insufficient_quota
# and billing codes, LiteLLM's budget_exceeded (proxies like SumoPod run on LiteLLM), and
# the plain spellings others use. Never a part of a code: "tokens_limit_reached" is about
# the request, not money. A code missing here gets the plain error, the safe side.
OUT_OF_CREDIT_CODES: Final = frozenset(
    {
        "insufficient_quota",
        "quota_exceeded",
        "billing_hard_limit_reached",
        "billing_not_active",
        "budget_exceeded",
        "insufficient_credits",
        "insufficient_balance",
        "credit_balance_too_low",
        "spend_limit_reached",
    }
)

type FailureKind = Literal["transient", "out_of_credit", "other"]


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


def failure_kind(failure: ProviderFailure | None) -> FailureKind:
    """What a failed model call calls for (D115). Out of credit: a 402, or any 4xx whose
    code says so, a quota 429 included; never retried. Transient: a 429 that isn't about
    credit, or a 500, 502, 503 or 504. Other: no provider answer (a timeout, a broken
    connection) or any other status."""
    if failure is None:
        return "other"
    is_client_error = failure.status_code in CLIENT_ERRORS
    if failure.status_code == OUT_OF_CREDIT_STATUS:
        return "out_of_credit"
    if is_client_error and _says_out_of_credit(failure.error_code):
        return "out_of_credit"
    if failure.status_code in TRANSIENT_STATUSES:
        return "transient"
    return "other"


def _says_out_of_credit(code: str | None) -> bool:
    return code is not None and code.lower() in OUT_OF_CREDIT_CODES


def _short_code(body: object) -> str | None:
    """The one code kept: a credit code wherever it sits, else the first word. LiteLLM puts
    the money word in "type" and the status again in "code" ({"type": "budget_exceeded",
    "code": "400"}), so a code of digits alone says nothing and is skipped."""
    try:
        fields = _ErrorFields.model_validate(body)
    except ValidationError:
        return None  # not an object: a plain-text or empty body
    words: list[str] = []
    for value in (*_codes(fields.error), *_codes(fields)):
        if isinstance(value, str) and SHORT_CODE.fullmatch(value) and not value.isdigit():
            words.append(value)
    for word in words:
        if _says_out_of_credit(word):
            return word
    return words[0] if words else None


def _codes(fields: _ErrorFields | None) -> tuple[object, ...]:
    """The code first, then the type: the code is the more precise of the two."""
    return () if fields is None else (fields.code, fields.type)
