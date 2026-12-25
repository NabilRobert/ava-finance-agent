"""An entry's name with a card or account number is refused as the request comes in (bug 124).

The check sits on the `EntryName` type (fields.py), so every route that takes a name refuses
it in one place: confirming a draft, the web form, changing a draft or a saved entry, the
admin's fix and a receipt upload's new entry. A new draft's message is free text and is
checked where it is read (entries/drafts.py), with the same detector.

A refused name is a validation error, which FastAPI would answer as its generic
`{"detail": [...]}`. That list echoes the name back, card number and all, and the bot,
WhatsApp and the web already read this refusal as `{"status": "sensitive_number"}` with a
422. So both Yosan's API and the web back end register `answer_sensitive_names`, which
answers that, and leaves every other validation error as FastAPI answers it.
"""

from collections.abc import Mapping, Sequence
from typing import Final

from fastapi import FastAPI, Request
from fastapi.exception_handlers import request_validation_exception_handler
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, Response
from pydantic_core import PydanticCustomError

from ava.parsing.sensitive import looks_sensitive

SENSITIVE_NUMBER: Final = "sensitive_number"  # the error's type, and the status callers read
UNPROCESSABLE: Final = 422


def refuse_sensitive_name(name: str) -> str:
    """Pydantic's after-validator for a name: its error type says why, so the handler below
    knows it without reading the message."""
    if looks_sensitive(name):
        raise PydanticCustomError(
            SENSITIVE_NUMBER,
            "the name looks like a card or account number: leave the number out",
        )
    return name


def _is_sensitive_refusal(error: RequestValidationError) -> bool:
    # Any one is enough: the generic answer would echo the number back with the other errors.
    # FastAPI types the list loosely; each item is Pydantic's error, a dict with a "type".
    problems: Sequence[Mapping[str, object]] = error.errors()
    for problem in problems:
        if problem.get("type") == SENSITIVE_NUMBER:
            return True
    return False


async def _answer_validation(request: Request, error: Exception) -> Response:
    if not isinstance(error, RequestValidationError):
        raise error  # registered for RequestValidationError only, so this can't happen
    if _is_sensitive_refusal(error):
        return JSONResponse({"status": SENSITIVE_NUMBER}, status_code=UNPROCESSABLE)
    return await request_validation_exception_handler(request, error)


def answer_sensitive_names(app: FastAPI) -> None:
    app.add_exception_handler(RequestValidationError, _answer_validation)
