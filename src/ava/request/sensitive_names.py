"""An entry's name with a card or account number is refused as the request comes in (bug 124).

The check sits on the `EntryName` type (fields.py), so every route that takes a name refuses
it in one place: confirming a draft, the web form, changing a draft or a saved entry, the
admin's fix and a receipt upload's new entry. A new draft's message is free text and is
checked where it is read (entries/drafts.py), with the same detector.

A refused name is a validation error, which FastAPI would answer as its generic
`{"detail": [...]}`. That list echoes the name back, card number and all, and the bot,
WhatsApp and the web already read this refusal as `{"status": "sensitive_number"}` with a
422. So both Yosan's API and the web back end register `answer_sensitive_names`, which
answers that. The check runs before the name's length and NUL checks, so a long name with a
card number is still refused as one. Every other validation error keeps FastAPI's list,
less each problem's `input`: a name refused for its length or a NUL could still carry a
card number, and no caller reads the echo (bug hunt 115).
"""

from collections.abc import Mapping, Sequence
from typing import Final

from fastapi import FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, Response
from pydantic_core import PydanticCustomError

from ava.parsing.sensitive import looks_sensitive

SENSITIVE_NUMBER: Final = "sensitive_number"  # the error's type, and the status callers read
UNPROCESSABLE: Final = 422


def refuse_sensitive_name(value: object) -> object:
    """Pydantic's before-validator for a name, so it runs ahead of the length check; its
    error type says why, so the handler below knows it without reading the message. Not
    text is left for the type check to refuse."""
    if isinstance(value, str) and looks_sensitive(value):
        raise PydanticCustomError(
            SENSITIVE_NUMBER,
            "the name looks like a card or account number: leave the number out",
        )
    return value


def _is_sensitive_refusal(error: RequestValidationError) -> bool:
    # Any one is enough: the generic answer would echo the number back with the other errors.
    # FastAPI types the list loosely; each item is Pydantic's error, a dict with a "type".
    problems: Sequence[Mapping[str, object]] = error.errors()
    for problem in problems:
        if problem.get("type") == SENSITIVE_NUMBER:
            return True
    return False


async def _answer_validation(_request: Request, error: Exception) -> Response:
    if not isinstance(error, RequestValidationError):
        raise error  # registered for RequestValidationError only, so this can't happen
    if _is_sensitive_refusal(error):
        return JSONResponse({"status": SENSITIVE_NUMBER}, status_code=UNPROCESSABLE)
    return JSONResponse({"detail": _without_input(error)}, status_code=UNPROCESSABLE)


def _without_input(error: RequestValidationError) -> object:
    """FastAPI's problem list, each without the value that was refused."""
    problems: Sequence[Mapping[str, object]] = error.errors()
    kept = [
        {key: value for key, value in problem.items() if key != "input"} for problem in problems
    ]
    return jsonable_encoder(kept)


def answer_sensitive_names(app: FastAPI) -> None:
    app.add_exception_handler(RequestValidationError, _answer_validation)
