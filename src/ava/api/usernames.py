"""A person's Yosan username over HTTP (D144): read it, check one, save one.

Each needs a person Ava knows and lets in, who has accepted the agreement (the people gate),
so nobody can ask which names are in use without being in Yosan; the web limits how often
a session checks. Saving records, so it is refused while they are frozen (D102). Every
answer is 200 with an outcome: "taken" comes with a free suggestion, never as an error.
"""

import uuid
from datetime import UTC, date, datetime
from typing import Annotated, Self

from fastapi import APIRouter, Query, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from ava.api.shared import CallerKey, plans_start_of, refusal_of, state_of
from ava.people.username_service import (
    CheckOutcome,
    Saved,
    SaveOutcome,
    check_username,
    has_username,
    save_username,
    suggested_username,
    username_state,
)
from ava.people.usernames import UsernameProblem
from ava.request.gates import Admission, Use

router = APIRouter()
TYPED_MAX_LENGTH = 200  # far over a username: what was typed is checked, not stored


class UsernameResponse(BaseModel):
    username: str | None  # None: not set yet
    suggestion: str  # a free one, worked out now and never saved
    changes_left: int
    next_change_on: date | None  # when a change comes back; None while some are left


class UsernameCheckResponse(BaseModel):
    outcome: CheckOutcome
    problem: UsernameProblem | None  # for invalid
    suggestion: str | None  # for taken and invalid


class UsernameBody(BaseModel):
    username: str = Field(max_length=TYPED_MAX_LENGTH)
    only_if_unset: bool = False  # Telegram's suggestion button: never changes a set one


class UsernameSavedResponse(BaseModel):
    outcome: SaveOutcome
    username: str | None
    problem: UsernameProblem | None
    suggestion: str | None
    next_change_on: date | None

    @classmethod
    def of(cls, saved: Saved) -> Self:
        return cls(
            outcome=saved.outcome,
            username=saved.username,
            problem=saved.problem,
            suggestion=saved.suggestion,
            next_change_on=saved.next_change_on,
        )


@router.get("/v1/people/{user_id}/username", response_model=UsernameResponse)
async def my_username(
    request: Request, user_id: uuid.UUID, caller_key: CallerKey = None
) -> UsernameResponse | JSONResponse:
    async with state_of(request).engine.begin() as connection:
        refusal = await refusal_of(
            connection,
            Admission(caller_key, None, user_id, None),
            "read",
            starts_on=plans_start_of(request),
        )
        if refusal is not None:
            return refusal
        state = await username_state(connection, user_id, datetime.now(UTC))
        suggestion = await suggested_username(connection, user_id)
    return UsernameResponse(
        username=state.username,
        suggestion=suggestion,
        changes_left=state.changes_left,
        next_change_on=state.next_change_on,
    )


@router.get("/v1/people/{user_id}/username/check", response_model=UsernameCheckResponse)
async def username_check(
    request: Request,
    user_id: uuid.UUID,
    name: Annotated[str, Query(max_length=TYPED_MAX_LENGTH)],
    caller_key: CallerKey = None,
) -> UsernameCheckResponse | JSONResponse:
    async with state_of(request).engine.begin() as connection:
        refusal = await refusal_of(
            connection,
            Admission(caller_key, None, user_id, None),
            "read",
            starts_on=plans_start_of(request),
        )
        if refusal is not None:
            return refusal
        checked = await check_username(connection, user_id, name)
    return UsernameCheckResponse(
        outcome=checked.outcome, problem=checked.problem, suggestion=checked.suggestion
    )


@router.post("/v1/people/{user_id}/username", response_model=UsernameSavedResponse)
async def username_save(
    request: Request, user_id: uuid.UUID, body: UsernameBody, caller_key: CallerKey = None
) -> UsernameSavedResponse | JSONResponse:
    async with state_of(request).engine.begin() as connection:
        admission = Admission(caller_key, None, user_id, None)
        # A sign-up needs one (D144), so a first one is open while frozen for not paying, as
        # the contact number is (bug 268); a change after that is a correction.
        use: Use = "correct" if await has_username(connection, user_id) else "pay"
        refusal = await refusal_of(connection, admission, use, starts_on=plans_start_of(request))
        if refusal is not None:
            return refusal
        saved = await save_username(
            connection, user_id, body.username, datetime.now(UTC), only_if_unset=body.only_if_unset
        )
    return UsernameSavedResponse.of(saved)
