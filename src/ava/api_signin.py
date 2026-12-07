"""Ava's routes for web sign-in links (D30), both behind the caller key.

POST /v1/people/{user_id}/signin-links   a link token for a person (the bot, on /web)
POST /v1/signin-links/redeem             who a token signs in; it works once (the web)
POST /v1/signin-links/preview            whose name a token shows, without using it (D36)
"""

import uuid
from datetime import UTC, datetime
from typing import Any

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import exists, select

from ava.api_shared import CallerKey, require_caller, state_of
from ava.content.tables import users
from ava.gates import not_pending
from ava.metadata.vocabulary import OwnerKind
from ava.web_signin import create_signin_token, preview_signin_token, redeem_signin_token

router = APIRouter()
LINK_GONE = "this sign-in link is used or expired: send /web to the bot for a new one"
# A token is 32 characters of URL-safe base64 (24 bytes); anything far longer is not one.
MAX_TOKEN_LENGTH = 64


class RedeemBody(BaseModel):
    token: str = Field(min_length=1, max_length=MAX_TOKEN_LENGTH)


@router.post("/v1/people/{user_id}/signin-links")
async def new_signin_link(
    request: Request, user_id: uuid.UUID, caller_key: CallerKey = None
) -> dict[str, str]:
    state = state_of(request)
    require_caller(state, caller_key)
    async with state.engine.begin() as connection:
        has_telegram = await connection.scalar(
            select(
                exists().where(users.c.user_id == user_id, users.c.telegram_user_id.is_not(None))
            ).where(not_pending(OwnerKind.USER, user_id))
        )
        if not has_telegram:
            raise HTTPException(status_code=404, detail="no Ava user with a Telegram account")
        token = await create_signin_token(connection, user_id, datetime.now(UTC))
    return {"token": token}


@router.post("/v1/signin-links/redeem")
async def redeem_signin_link(
    request: Request, body: RedeemBody, caller_key: CallerKey = None
) -> dict[str, Any]:
    state = state_of(request)
    require_caller(state, caller_key)
    async with state.engine.begin() as connection:
        person = await redeem_signin_token(connection, body.token, datetime.now(UTC))
    if person is None:
        raise HTTPException(status_code=410, detail=LINK_GONE)
    return {
        "user_id": str(person.user_id),
        "telegram_user_id": person.telegram_user_id,
        "status": person.status,
    }


@router.post("/v1/signin-links/preview")
async def preview_signin_link(
    request: Request, body: RedeemBody, caller_key: CallerKey = None
) -> dict[str, str | None]:
    state = state_of(request)
    require_caller(state, caller_key)
    async with state.engine.connect() as connection:
        preview = await preview_signin_token(connection, body.token, datetime.now(UTC))
    if preview is None:
        raise HTTPException(status_code=410, detail=LINK_GONE)
    return {"display_name": preview.display_name, "username": preview.username}
