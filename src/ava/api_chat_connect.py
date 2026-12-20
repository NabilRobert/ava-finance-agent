"""Connect Telegram's routes (D73): the web asks for a token, the bot claims and confirms it.

POST /v1/people/{user_id}/chat-connect   a one-time token for t.me/<bot>?start=connect_<token>
POST /v1/chat-connect/claim              the bot: this Telegram opened it; the masked email
POST /v1/chat-connect/confirm            the bot: Yes (linked and let in) or No (token gone)

A refused claim or confirm says why: 410 for a token that is used, expired or another
Telegram's, 409 for a Telegram that already has its own account.
"""

import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from ava.api_shared import state_of
from ava.fields import BIGINT_MAX, PersonName, Username
from ava.signin.chat_connect import (
    CONNECT_LIFETIME,
    Claim,
    Refusal,
    TelegramAccount,
    claim_connect_token,
    confirm_connect,
    create_connect_token,
    decline_connect,
)

router = APIRouter()
MAX_TOKEN_LENGTH = 64
REFUSALS = {
    Refusal.GONE: (410, "this connect link is used or expired: open a new one from the web page"),
    Refusal.HAS_ACCOUNT: (
        409,
        "this Telegram already has its own Yosan account: sign in with Telegram instead",
    ),
}


class TokenBody(BaseModel):
    token: str = Field(min_length=1, max_length=MAX_TOKEN_LENGTH)
    telegram_user_id: int = Field(gt=0, le=BIGINT_MAX)


class ConfirmBody(TokenBody):
    approve: bool
    display_name: PersonName
    username: Username | None = None


def _refused(refusal: Refusal) -> HTTPException:
    status, detail = REFUSALS[refusal]
    return HTTPException(status_code=status, detail={"reason": refusal.value, "message": detail})


@router.post("/v1/people/{user_id}/chat-connect")
async def new_connect_token(request: Request, user_id: uuid.UUID) -> dict[str, Any]:
    state = state_of(request)
    async with state.engine.begin() as connection:
        token = await create_connect_token(connection, user_id, datetime.now(UTC))
    if token is None:
        raise HTTPException(status_code=409, detail="this account already has a Telegram")
    return {"token": token, "minutes": CONNECT_LIFETIME // timedelta(minutes=1)}


@router.post("/v1/chat-connect/claim")
async def claim(request: Request, body: TokenBody) -> dict[str, str]:
    state = state_of(request)
    async with state.engine.begin() as connection:
        claimed = await claim_connect_token(
            connection, body.token, body.telegram_user_id, datetime.now(UTC)
        )
    if not isinstance(claimed, Claim):
        raise _refused(claimed)
    return {"masked_email": claimed.masked_email}


@router.post("/v1/chat-connect/confirm")
async def confirm(request: Request, body: ConfirmBody) -> dict[str, Any]:
    state = state_of(request)
    now = datetime.now(UTC)
    async with state.engine.begin() as connection:
        if not body.approve:
            await decline_connect(connection, body.token, body.telegram_user_id, now)
            return {"status": "declined"}
        account = TelegramAccount(body.telegram_user_id, body.display_name, body.username)
        connected = await confirm_connect(connection, body.token, account, now)
    if isinstance(connected, Refusal):
        raise _refused(connected)
    return {
        "status": "connected",
        "user_id": str(connected.user_id),
        "approval_status": connected.status,
        "language": connected.language,
    }
