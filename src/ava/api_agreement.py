"""The user agreement: its text for the front ends, and accepting it (D35).

GET  /v1/agreement?language=id         the current version's number and its text
POST /v1/people/{user_id}/agreement    someone already in Ava accepts the current version

A newcomer accepts through `POST /v1/people/telegram` (`accepted_version`)
instead, so they are registered and their acceptance recorded in one transaction.
"""

import uuid
from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy import select

from ava.agreement import CURRENT_VERSION, Language, OperatorNotSetError, agreement_text
from ava.agreement.acceptance import record_acceptance
from ava.api_shared import CallerKey, require_caller, state_of
from ava.content.tables import users
from ava.metadata.vocabulary import AgreementChannel

router = APIRouter()
SERVICE_UNAVAILABLE = 503


def stale_agreement() -> HTTPException:
    """Nobody accepts a text they weren't shown: the front end shows the new one."""
    return HTTPException(
        status_code=409, detail=f"the agreement is now version {CURRENT_VERSION}: show it again"
    )


class AcceptanceBody(BaseModel):
    version: int = Field(gt=0)
    channel: AgreementChannel = AgreementChannel.WEB


@router.get("/v1/agreement")
async def current_agreement(
    request: Request, language: Annotated[Language, Query()] = "id", caller_key: CallerKey = None
) -> dict[str, object]:
    state = state_of(request)
    require_caller(state, caller_key)
    try:
        text = agreement_text(language, state.operator.name, state.operator.contact)
    except OperatorNotSetError as error:
        raise HTTPException(status_code=SERVICE_UNAVAILABLE, detail=str(error)) from None
    return {"version": CURRENT_VERSION, "language": language, "text": text}


@router.post("/v1/people/{user_id}/agreement")
async def accept_agreement(
    request: Request, user_id: uuid.UUID, body: AcceptanceBody, caller_key: CallerKey = None
) -> dict[str, object]:
    """For someone who joined before this version: their name and status stay as they are."""
    state = state_of(request)
    require_caller(state, caller_key)
    if body.version != CURRENT_VERSION:
        raise stale_agreement()
    async with state.engine.begin() as connection:
        known = await connection.scalar(select(users.c.user_id).where(users.c.user_id == user_id))
        if known is None:
            raise HTTPException(status_code=404, detail="no Ava user with this id")
        await record_acceptance(connection, user_id, body.version, body.channel, datetime.now(UTC))
    return {"user_id": str(user_id), "needs_agreement": False}
