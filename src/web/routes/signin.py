"""Signing in with the one-time link and code from a chat (Telegram's /web, WhatsApp's "web"),
and signing out everywhere (2.2, D118).

POST /api/login/link          the link's token and the chat's code → a session (D30)
POST /api/login/link/preview  whose name a link shows, without spending it (D36)
POST /api/sessions/end        sign out everywhere: every browser, this one included

The link alone signs nobody in: the page posts the token with the 6-digit code from the
chat. A wrong code answers 401 with the tries left, and the fifth kills the link (410).
Every new session sends the person the bot's sign-in notice (web/signin_notice.py); for
someone whose only chat is WhatsApp, Ava kept it as the link was spent (D117).
"""

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from ava_client.email import SignedInResponse
from web.sessions import Change, from_ava_page
from web.signin_notice import start_told_session
from web.state import forwarded, web_state

router = APIRouter()
MAX_SIGNIN_TOKEN_LENGTH = 64  # Ava's tokens are 32 characters
SIGNIN_CODE_PATTERN = r"^[0-9]{6}$"
OK = 200


class PreviewBody(BaseModel):
    token: str = Field(min_length=1, max_length=MAX_SIGNIN_TOKEN_LENGTH)


class SigninLinkBody(PreviewBody):
    code: str = Field(pattern=SIGNIN_CODE_PATTERN)


@router.post("/api/login/link", dependencies=[Depends(from_ava_page)])
async def login_with_link(request: Request, body: SigninLinkBody) -> JSONResponse:
    """Spends the link only with its right code; the page posts both after the code is in."""
    state = web_state(request)
    answer = await state.ava.call("POST", "/v1/signin-links/redeem", body=body.model_dump())
    if answer.status_code != OK:
        return forwarded(answer)
    person: SignedInResponse = answer.json()
    csrf_token = await start_told_session(request, person)
    return JSONResponse({"status": person["status"], "csrf_token": csrf_token})


@router.post("/api/login/link/preview", dependencies=[Depends(from_ava_page)])
async def preview_link(request: Request, body: PreviewBody) -> JSONResponse:
    """ "Masuk sebagai …" above the code boxes; the token stays unspent (D36)."""
    path = "/v1/signin-links/preview"
    response = await web_state(request).ava.call("POST", path, body={"token": body.token})
    return forwarded(response)


@router.post("/api/sessions/end")
async def sign_out_everywhere(request: Request, person: Change) -> JSONResponse:
    answer = await web_state(request).ava.call("POST", f"/v1/people/{person.user_id}/sessions/end")
    if answer.status_code == OK:
        request.session.clear()
    return forwarded(answer)
