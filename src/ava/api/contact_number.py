"""A payer's contact number over HTTP (D153): save it, or remove it. Reading it comes with
GET /v1/people/{user_id}/plan-request, for the pages and chats that ask for it.

PUT    /v1/people/{user_id}/contact-number  what was typed; a bad one is a 200 with why
DELETE /v1/people/{user_id}/contact-number  a 409 "still_paying" while a paid plan needs it

Saving is refused while plans are off (404), as only people who sign up are asked. While
frozen (D102), changing or removing a number goes on, as the agreement promises both; giving a
first one is new, and is refused. Never log a body of these.
"""

import uuid
from datetime import UTC, datetime
from typing import Final

from fastapi import APIRouter, Request, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from ava.api.payments import NO_STORE, require_plans_on
from ava.api.shared import CallerKey, plans_start_of, refusal_of, state_of
from ava.payments.contact_number import has_number_held, remove_number, save_number
from ava.payments.vocabulary import PlanRequestError, RequestProblem
from ava.people.phone_numbers import NumberProblem
from ava.request.gates import Admission, Use

router = APIRouter(prefix="/v1/people/{user_id}/contact-number")
TYPED_MAX_CHARS: Final = 100  # far over any number: what was typed is read, not stored


class ContactNumberBody(BaseModel):
    number: str = Field(max_length=TYPED_MAX_CHARS)  # as typed


class ContactNumberSavedResponse(BaseModel):
    number: str | None  # the one they have now, in E.164; None: still none
    problem: NumberProblem | None  # why the typed one wasn't saved; None: it was


@router.put("", response_model=ContactNumberSavedResponse)
async def save_contact_number(
    request: Request,
    response: Response,
    user_id: uuid.UUID,
    body: ContactNumberBody,
    caller_key: CallerKey = None,
) -> ContactNumberSavedResponse | JSONResponse:
    response.headers.update(NO_STORE)
    admission = Admission(caller_key, None, user_id, None)
    async with state_of(request).engine.begin() as connection:
        await require_plans_on(request, connection, user_id)
        # Given for paying (D153), so open while frozen for not paying too (D160).
        use: Use = "correct" if await has_number_held(connection, user_id) else "pay"
        refusal = await refusal_of(connection, admission, use, starts_on=plans_start_of(request))
        if refusal is not None:
            return refusal
        saved = await save_number(connection, user_id, body.number, datetime.now(UTC))
    return ContactNumberSavedResponse(number=saved.number, problem=saved.problem)


@router.delete("", response_model=ContactNumberSavedResponse)
async def remove_contact_number(
    request: Request, user_id: uuid.UUID, caller_key: CallerKey = None
) -> ContactNumberSavedResponse | JSONResponse:
    admission = Admission(caller_key, None, user_id, None)
    starts_on = state_of(request).payments.starts_on
    async with state_of(request).engine.begin() as connection:
        refusal = await refusal_of(
            connection, admission, "correct", starts_on=plans_start_of(request)
        )
        if refusal is not None:
            return refusal
        if not await remove_number(connection, user_id, datetime.now(UTC), starts_on):
            raise PlanRequestError(RequestProblem.STILL_PAYING)
    return ContactNumberSavedResponse(number=None, problem=None)
