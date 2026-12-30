"""Connect Telegram's routes (D73): the web asks for a token, the bot claims and confirms it.

POST /v1/people/{user_id}/chat-connect   a one-time token for t.me/<bot>?start=connect_<token>
POST /v1/chat-connect/claim              the bot: this Telegram opened it; the masked email
POST /v1/chat-connect/confirm            the bot: Yes (linked and let in) or No (token gone)
DELETE /v1/people/{user_id}/signup       Cancel sign-up on the page: the address is freed
                                         and the account goes at the next purge (bug 111)

A refused claim or confirm says why: 410 for a token that is used, expired or another
Telegram's, 409 for a Telegram that already has its own account, and 403 for a Telegram
on the blocked list (D91), which the bot answers with silence, as anyone blocked hears
nothing. The web sign-up stays pending and goes with the 7-day clean-up (D94), unless its
page cancels it first (`signin/signup_cancel.py`); only a sign-up with no chat can be
cancelled, and any other account answers 409, changing nothing.
"""

import uuid
from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from ava.api.account_models import (
    ChatClaimResponse,
    ChatConnectedResponse,
    ChatDeclinedResponse,
    ConnectTokenResponse,
    SignUpCancelledResponse,
)
from ava.api.shared import state_of
from ava.deletion.blocked_list import is_blocked_telegram
from ava.metadata.vocabulary import ApprovalStatus
from ava.plans.free_month_list import note_if_free_month_used
from ava.request.fields import BIGINT_MAX, PersonName, Username
from ava.signin.chat_connect import (
    CONNECT_LIFETIME,
    Claim,
    Refusal,
    TelegramAccount,
    TokenRefusal,
    claim_connect_token,
    confirm_connect,
    create_connect_token,
    decline_connect,
)
from ava.signin.signup_cancel import cancel_signup

router = APIRouter()
MAX_TOKEN_LENGTH = 64
REFUSALS = {
    Refusal.GONE: (410, "this connect link is used or expired: open a new one from the web page"),
    Refusal.HAS_ACCOUNT: (
        409,
        "this Telegram already has its own Yosan account: sign in with Telegram instead",
    ),
    Refusal.BLOCKED: (403, "this Telegram can't connect to Yosan"),
    Refusal.HAS_WHATSAPP: (
        410,
        "this account connected a WhatsApp meanwhile: it carries on there, without Telegram",
    ),
}
TOKEN_REFUSALS = {
    TokenRefusal.HAS_TELEGRAM: "this account already has a Telegram",
    TokenRefusal.HAS_WHATSAPP: (
        "this account has a WhatsApp, which stays its chat: Telegram isn't connected to it"
    ),
}
NOT_A_SIGNUP = "only a sign-up that hasn't connected a chat can be cancelled: sign out instead"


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


@router.post("/v1/people/{user_id}/chat-connect", response_model=ConnectTokenResponse)
async def new_connect_token(request: Request, user_id: uuid.UUID) -> ConnectTokenResponse:
    state = state_of(request)
    async with state.engine.begin() as connection:
        token = await create_connect_token(connection, user_id, datetime.now(UTC))
    if isinstance(token, TokenRefusal):
        raise HTTPException(status_code=409, detail=TOKEN_REFUSALS[token])
    return ConnectTokenResponse(token=token, minutes=CONNECT_LIFETIME // timedelta(minutes=1))


@router.post("/v1/chat-connect/claim", response_model=ChatClaimResponse)
async def claim(request: Request, body: TokenBody) -> ChatClaimResponse:
    state = state_of(request)
    async with state.engine.begin() as connection:
        if await is_blocked_telegram(connection, state.keys.master_key, body.telegram_user_id):
            raise _refused(Refusal.BLOCKED)
        claimed = await claim_connect_token(
            connection, body.token, body.telegram_user_id, datetime.now(UTC)
        )
    if not isinstance(claimed, Claim):
        raise _refused(claimed)
    return ChatClaimResponse(masked_email=claimed.masked_email)


@router.post(
    "/v1/chat-connect/confirm", response_model=ChatDeclinedResponse | ChatConnectedResponse
)
async def confirm(
    request: Request, body: ConfirmBody
) -> ChatDeclinedResponse | ChatConnectedResponse:
    state = state_of(request)
    now = datetime.now(UTC)
    async with state.engine.begin() as connection:
        if not body.approve:
            await decline_connect(connection, body.token, body.telegram_user_id, now)
            return ChatDeclinedResponse()
        if await is_blocked_telegram(connection, state.keys.master_key, body.telegram_user_id):
            raise _refused(Refusal.BLOCKED)  # listed between the claim and the Yes
        account = TelegramAccount(body.telegram_user_id, body.display_name, body.username)
        connected = await confirm_connect(connection, body.token, account, now)
        if not isinstance(connected, Refusal):  # D160: a Telegram that had a free month
            await note_if_free_month_used(connection, state.keys.master_key, connected.user_id, now)
    if isinstance(connected, Refusal):
        raise _refused(connected)
    return ChatConnectedResponse(
        user_id=connected.user_id,
        approval_status=ApprovalStatus(connected.status),
        language=connected.language,
    )


@router.delete("/v1/people/{user_id}/signup", response_model=SignUpCancelledResponse)
async def cancel_unconnected_signup(
    request: Request, user_id: uuid.UUID
) -> SignUpCancelledResponse:
    async with state_of(request).engine.begin() as connection:
        if not await cancel_signup(connection, user_id, datetime.now(UTC)):
            raise HTTPException(status_code=409, detail=NOT_A_SIGNUP)
    return SignUpCancelledResponse()
